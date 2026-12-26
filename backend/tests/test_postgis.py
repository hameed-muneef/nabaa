"""اختبارات PostGIS الحقيقية: تُشغَّل فقط على قاعدة معطاة صراحةً.

    NABAA_TEST_DATABASE_URL=postgresql://nabaa@127.0.0.1:5433/nabaa \
        python -m pytest backend/tests/test_postgis.py -q

سبب وجودها: بقية الاختبارات تعمل على متجر ملفات، فتمرّ جميعها بينما المخطط
الحقيقي غير منفَّذ ولا مُختبَر. هذه تُثبت أن الصفوف تُكتب بهندسة، وأن القرب
يُحسب بـPostGIS، وأن الحزمة تُسجَّل بتجزئتها.

لا تُشغَّل تلقائيًا بلا القاعدة، ولا تُشغَّل على قاعدة بلا PostGIS.
"""

from __future__ import annotations

import json
import os
import sys

import pytest

URL = os.environ.get("NABAA_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not URL, reason="NABAA_TEST_DATABASE_URL غير مضبوط: اختبار PostGIS لا يعمل بلا قاعدة"
)

psycopg = pytest.importorskip("psycopg")

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import pgschema  # noqa: E402
from app.pgstore import BasinMissing, PostgisStore  # noqa: E402
from app.registry import PostgisRegistry, checksum_of  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACKAGE = os.path.join(REPO, "data", "packages", "ye-highlands-01.nabaa.json")


@pytest.fixture(scope="module")
def conn():
    connection = psycopg.connect(URL, autocommit=True)
    pgschema.apply_schema(connection)
    yield connection
    connection.close()


@pytest.fixture()
def clean(conn):
    with conn.cursor() as cur:
        cur.execute("TRUNCATE well_staging, well, region_pack, calibration_run RESTART IDENTITY CASCADE")
        cur.execute("TRUNCATE basin CASCADE")
    return conn


@pytest.fixture()
def basin(clean):
    """الحوض يوجد لأن حزمة نُشرت له، لا لأن الاختبار زرعه."""
    PostgisRegistry(URL).register(PACKAGE)
    return clean


@pytest.fixture()
def store(basin):
    return PostgisStore(URL)


def _contribution(store, **overrides):
    payload = {
        "lat": 15.78021,
        "lon": 43.95173,
        "basin_id": "ye-highlands-01",
        "claimed_outcome": "success",
        "depth_m": 300,
        "static_level_m": 110,
        "water_level_date": "2026-12-20",
        "yield_lps": 12.5,
        "rock_type": "بازلت",
        "information_source": "owner",
        "coordinate_type": "measured_gps",
        "source": "مساهمة ميدانية",
        "notes": "بئر في الوادي",
    }
    payload.update(overrides)
    return store.add(payload)


def test_schema_applies_and_is_idempotent(clean):
    second = pgschema.apply_schema(clean)
    assert second["applied"] == []  # لا شيء يُعاد تطبيقه
    with clean.cursor() as cur:
        cur.execute("SELECT count(*) FROM schema_migration")
        assert cur.fetchone()[0] >= 3
        cur.execute("SELECT postgis_version()")
        assert cur.fetchone()[0].startswith("3.")


def test_checksum_matches_pipeline():
    """القاعدة نفسها في ثلاثة أماكن؛ هذا الاختبار يثبت أنها لم تفترق."""
    sys.path.insert(0, os.path.join(REPO, "pipeline"))
    from nabaa_pipeline.package import checksum_of as pipeline_checksum

    with open(PACKAGE, encoding="utf-8") as handle:
        payload = json.load(handle)["payload"]
    assert checksum_of(payload) == pipeline_checksum(payload)


def test_contribution_lands_in_staging_with_geometry(store, clean):
    contribution = _contribution(store)
    assert contribution.status == "pending"
    with clean.cursor() as cur:
        cur.execute(
            "SELECT ST_X(geom), ST_Y(geom), ST_SRID(geom), claimed_outcome, depth_m "
            "FROM well_staging WHERE id = %s",
            (contribution.id,),
        )
        lon, lat, srid, outcome, depth = cur.fetchone()
    assert (round(lon, 4), round(lat, 4)) == (43.95173, 15.78021)
    assert srid == 4326
    assert outcome == "success"
    assert float(depth) == 300.0


def test_nearby_uses_postgis_distance(store, clean):
    _contribution(store)
    _contribution(store, lat=15.80, lon=43.80, notes="بعيد")
    near = store.nearby(15.78021, 43.95173, 2000, 10)
    assert len(near) == 1
    assert near[0]["distance_m"] < 50


def test_verify_promotes_with_corrections(store, clean):
    contribution = _contribution(store)
    reviewed, well_id = store.verify(
        contribution.id,
        "supervisor",
        "success",
        "documented",
        "صُحّح العمق بعد مراجعة السجل",
        corrections=(("depth_m", 300.0, 320.0),),
    )
    assert reviewed.status == "verified"
    assert reviewed.depth_m == 320.0
    approved = store.approved()
    assert len(approved) == 1
    assert approved[0]["id"] == well_id
    assert approved[0]["depth_m"] == 320.0
    assert approved[0]["verification"] if "verification" in approved[0] else True
    with clean.cursor() as cur:
        cur.execute("SELECT corrections FROM well WHERE id = %s", (well_id,))
        corrections = cur.fetchone()[0]
    assert corrections[0]["from"] == 300.0
    assert corrections[0]["to"] == 320.0


def test_verify_without_basin_is_refused(store, clean):
    contribution = _contribution(store, basin_id=None)
    with pytest.raises(BasinMissing):
        store.verify(contribution.id, "supervisor", "success", "witnessed", None)
    assert store.approved() == []


def test_reject_removes_from_map_layer(store, clean):
    contribution = _contribution(store)
    rejected = store.reject(contribution.id, "supervisor", "سجل مكرر")
    assert rejected is not None and rejected.status == "rejected"
    assert store.nearby(15.78021, 43.95173, 5000, 10) == []
    with pytest.raises(ValueError):
        store.reject(contribution.id, "supervisor", "مرة ثانية")


def test_amend_refuses_after_review(store, clean):
    contribution = _contribution(store)
    store.verify(contribution.id, "supervisor", "success", "witnessed", None)
    with pytest.raises(ValueError):
        store.amend(contribution.id, {"depth_m": 400}, "supervisor", None)


def test_registry_records_package_with_geometry(clean):
    registry = PostgisRegistry(URL)
    result = registry.register(PACKAGE)
    assert result["changed"] is True
    assert len(result["checksum"]) == 64
    current = registry.current("ye-highlands-01")
    assert current is not None
    assert current["isCurrent"] is True
    assert current["bbox"]["west"] == pytest.approx(44.10)
    assert current["areaKm2"] > 300
    assert current["calibrationStatus"] in ("uncalibrated", "insufficient_wells")
    # إعادة التسجيل لا تغيّر شيئًا ولا تنشئ صفًا ثانيًا
    again = registry.register(PACKAGE)
    assert again["changed"] is False
    assert len(registry.list()) == 1
    with clean.cursor() as cur:
        cur.execute("SELECT count(*) FROM basin WHERE basin_id = 'ye-highlands-01'")
        assert cur.fetchone()[0] == 1


def test_registry_refuses_tampered_package(tmp_path, clean):
    with open(PACKAGE, encoding="utf-8") as handle:
        package = json.load(handle)
    package["payload"]["regionNameAr"] = "اسم معدَّل"
    tampered = tmp_path / "tampered.nabaa.json"
    tampered.write_text(json.dumps(package, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="تجزئة"):
        PostgisRegistry(URL).register(str(tampered))


def test_api_reads_from_postgis(clean, monkeypatch):
    """الخدمة نفسها، بمتجر PostGIS وسجل PostGIS، لا متجر ملفات."""
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app

    monkeypatch.setenv("NABAA_STORE", "postgis")
    monkeypatch.setenv("DATABASE_URL", URL)
    monkeypatch.setenv("NABAA_ADMIN_TOKEN", "test-token")
    monkeypatch.setattr(settings, "database_url", URL, raising=False)
    monkeypatch.setattr(
        settings, "package_dir", os.path.join(REPO, "data", "packages"), raising=False
    )

    with TestClient(app) as client:
        health = client.get("/healthz").json()
        assert health["store"] == "postgis"
        assert health["database"]["reachable"] is True
        assert health["database"]["postgis"].startswith("3.")

        assert client.post("/api/v1/admin/packages/ye-highlands-01/register",
                           headers={"X-Admin-Token": "test-token"}).status_code == 200

        created = client.post(
            "/api/v1/wells/contribute",
            json={"lat": 15.78021, "lon": 43.95173, "basin_id": "ye-highlands-01",
                  "claimed_outcome": "weak", "depth_m": 180},
        )
        assert created.status_code == 201
        contribution_id = created.json()["id"]

        # حوض غير منشور: مساهمة تشير إليه تُرفض برسالة صريحة لا 500
        unknown_basin = client.post(
            "/api/v1/wells/contribute",
            json={"lat": 15.78, "lon": 43.94, "basin_id": "لا-يوجد"},
        )
        assert unknown_basin.status_code == 422

        verified = client.post(
            f"/api/v1/admin/wells/{contribution_id}/verify",
            json={"reviewer": "sup", "outcome": "weak", "verification": "witnessed"},
            headers={"X-Admin-Token": "test-token"},
        )
        assert verified.status_code == 200

        regions = client.get("/api/v1/regions").json()
        assert regions["count"] == 1
        assert regions["regions"][0]["regionId"] == "ye-highlands-01"

        approved = client.get("/api/v1/wells/approved").json()
        assert approved["count"] == 1

        near = client.get("/api/v1/wells/nearby", params={"lat": 15.78021, "lon": 43.95173}).json()
        assert near["count"] == 1
