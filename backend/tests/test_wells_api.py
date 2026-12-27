"""اختبارات مساهمات الآبار وأحدث حزمة: بلا قاعدة بيانات وبلا شبكة."""

from __future__ import annotations

import json
import os
import shutil

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
AMRAN = "amran_khamir_kharif_banisuraim"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    package_dir = tmp_path / "packages"
    package_dir.mkdir()
    for suffix in (".nabaa.json", ".manifest.json"):
        source = os.path.join(REPO, "data", "packages", f"{AMRAN}{suffix}")
        if os.path.exists(source):
            shutil.copy(source, package_dir / f"{AMRAN}{suffix}")
    monkeypatch.setattr(settings, "package_dir", str(package_dir), raising=False)
    monkeypatch.setenv("NABAA_STAGING_FILE", str(tmp_path / "staging.json"))
    monkeypatch.delenv("NABAA_ADMIN_TOKEN", raising=False)
    with TestClient(app) as test_client:
        yield test_client


def test_contribution_lands_in_staging_only(client):
    response = client.post(
        "/api/v1/wells/contribute",
        json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "success", "depth_m": 120},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "pending"
    assert "منطقة الاستقبال" in body["note"]


def test_contribution_rejects_unknown_outcome(client):
    response = client.post(
        "/api/v1/wells/contribute", json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "maybe"}
    )
    assert response.status_code == 422


def test_verify_is_disabled_when_no_admin_token_is_configured(client):
    created = client.post(
        "/api/v1/wells/contribute", json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "success"}
    ).json()
    response = client.post(
        f"/api/v1/admin/wells/{created['id']}/verify",
        json={"reviewer": "rev-1", "outcome": "success", "verification": "witnessed"},
    )
    assert response.status_code == 503
    assert "NABAA_ADMIN_TOKEN" in response.json()["detail"]


def test_verify_promotes_a_contribution_when_authorised(client, monkeypatch):
    monkeypatch.setenv("NABAA_ADMIN_TOKEN", "test-token")
    created = client.post(
        "/api/v1/wells/contribute", json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "success"}
    ).json()
    response = client.post(
        f"/api/v1/admin/wells/{created['id']}/verify",
        json={"reviewer": "rev-1", "outcome": "success", "verification": "witnessed"},
        headers={"X-Admin-Token": "test-token"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "verified"
    assert response.json()["well_id"] == 1


def test_verify_refuses_a_claim_as_verification(client, monkeypatch):
    monkeypatch.setenv("NABAA_ADMIN_TOKEN", "test-token")
    created = client.post(
        "/api/v1/wells/contribute", json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "success"}
    ).json()
    response = client.post(
        f"/api/v1/admin/wells/{created['id']}/verify",
        json={"reviewer": "rev-1", "outcome": "success", "verification": "claim"},
        headers={"X-Admin-Token": "test-token"},
    )
    assert response.status_code == 422


def test_verify_needs_a_known_outcome(client, monkeypatch):
    monkeypatch.setenv("NABAA_ADMIN_TOKEN", "test-token")
    created = client.post(
        "/api/v1/wells/contribute", json={"lat": 15.98, "lon": 43.95, "claimed_outcome": "success"}
    ).json()
    response = client.post(
        f"/api/v1/admin/wells/{created['id']}/verify",
        json={"reviewer": "rev-1", "outcome": "unknown", "verification": "witnessed"},
        headers={"X-Admin-Token": "test-token"},
    )
    assert response.status_code == 422


def test_latest_pack_returns_the_manifest_and_is_honest_about_wells(client):
    response = client.get(f"/api/v1/packs/latest?basin={AMRAN}")
    assert response.status_code == 200
    body = response.json()
    assert body["region_id"] == AMRAN
    # «غير معايَر» لا «آبار غير كافية»: سجل الأساس صفر بئر، والقاعدة في registry
    # أن count=0 يعني uncalibrated. المانيفست القديم كان يقول insufficient_wells
    # بخط اليد، والمانيفست الآن مولَّد من الحزمة بنفس قاعدة الكود.
    assert body["calibration_status"] == "uncalibrated"
    assert body["confidence_cap"] == "low"
    assert body["wells"]["total"] == 0
    assert body["cv_metrics"] is None
    assert all(layer["resolution_m"] for layer in body["layers"])
    assert all(layer["data_freshness_date"] for layer in body["layers"])
    assert body["download_url"].endswith("/download")


def test_latest_pack_for_unknown_basin_is_404(client):
    assert client.get("/api/v1/packs/latest?basin=nope").status_code == 404
