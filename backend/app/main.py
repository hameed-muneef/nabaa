"""خدمة نبع: سطح API واحد للحزم، ولا شيء ثقيل يُحسب في مسار الطلب."""

from __future__ import annotations

import json
import os

import hmac

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from fastapi.responses import Response

from . import db
from .config import settings
from . import registry as registry_module
from . import wells as wells_module
from .pgstore import BasinMissing
from .repository import PackageNotFound, PackageRepository

API_VERSION = "v1"

# التطبيق يعمل داخل WebView على أصل مختلف (capacitor://localhost) وفي التطوير على
# منافذ محلية، فبلا هذه القائمة يرفض المتصفح كل إرسال قبل أن يصل. القائمة من البيئة،
# والافتراضي أصول التطوير والتغليف فقط، ولا يشمل أي نطاق عام.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173,http://localhost:4173,http://localhost:8127,"
    "capacitor://localhost,https://localhost"
)

app = FastAPI(
    title="نبع — خدمة حزم المناطق",
    version="0.1.0",
    description="تخدم حزم المناطق التي يبنيها خط الإنتاج، ولا تحسب شيئًا في مسار الطلب.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.environ.get("NABAA_CORS_ORIGINS", DEFAULT_CORS_ORIGINS).split(",")
        if origin.strip()
    ],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "X-Admin-Token"],
)



def require_app_key(x_app_key: str | None = Header(default=None)) -> None:
    """مفتاح التطبيق على المساهمة العامة.

    المساهمة العامة كانت مفتوحة: أي أحد يستطيع كتابة صفوف في منطقة الاستقبال على
    خدمة منشورة. المفتاح هنا هو مفتاح التطبيق (سرّ واحد يُثبَّت في التطبيق وفي
    الخدمة)، لا حساب مستخدم: لا تسجيل، ولا كلمات سر، ولا نظام حسابات.

    في وضع PostGIS (النشر) المفتاح إلزامي وإن غاب فالمساهمة معطَّلة 503، لأن
    الافتراضي المفتوح على خدمة منشورة ليس خيارًا. في وضع الملفات (تطوير واختبار
    بلا قاعدة) تبقى مفتوحة، ويعلن /healthz ذلك بصراحة.
    """
    expected = os.environ.get("NABAA_APP_KEY")
    if not expected:
        if settings.database_url:
            raise HTTPException(
                status_code=503,
                detail="المساهمة معطَّلة: لم يُضبط NABAA_APP_KEY على الخدمة.",
            )
        return
    if not x_app_key or not hmac.compare_digest(x_app_key, expected):
        raise HTTPException(status_code=403, detail="مفتاح التطبيق غير صحيح")


def repository() -> PackageRepository:
    return PackageRepository(settings.package_dir, settings.max_package_bytes)


@app.get("/healthz")
def healthz() -> dict:
    repo = repository()
    body = {
        "status": "ok",
        "apiVersion": API_VERSION,
        "packages": len(repo.list()),
        "packageDir": repo.package_dir,
        "database": db.health(),
        "store": wells_module.store_backend(),
        "contributeAuth": "app-key" if os.environ.get("NABAA_APP_KEY") else "open-dev",
    }
    # الحالة تُقاس لا تُدّعى: عدد المساهمات والآبار يأتي من المتجر الفعّال.
    try:
        body["wells"] = wells_module.store().counts()
    except Exception as error:  # noqa: BLE001 - العطل نفسه هو المعلومة
        body["wells"] = {"error": str(error)}
    try:
        body["registry"] = {
            "configured": settings.database_url is not None,
            "regions": [
                {"regionId": row["regionId"], "packageVersion": row["packageVersion"],
                 "checksum": row["checksum"], "calibrationStatus": row["calibrationStatus"],
                 "signerKeyId": row.get("signerKeyId")}
                for row in registry().list()
                if row["isCurrent"]
            ],
        }
    except Exception as error:  # noqa: BLE001
        body["registry"] = {"configured": settings.database_url is not None, "error": str(error)}
    return body


def registry() -> registry_module.PostgisRegistry:
    """سجل الحزم في PostGIS. بلا DATABASE_URL لا سجل، وهذا يُقال بـ503 لا يُتجاهل."""
    if not settings.database_url:
        raise HTTPException(
            status_code=503,
            detail="سجل الحزم غير مهيأ: لم يُضبط DATABASE_URL.",
        )
    return registry_module.PostgisRegistry()


@app.get("/api/v1/regions")
def list_regions() -> dict:
    """المناطق المسجّلة في PostGIS: ما نُشر فعلًا، لا ما على القرص فقط."""
    rows = registry().list()
    return {"count": len(rows), "regions": rows}


@app.get("/api/v1/regions/{region_id}")
def get_region(region_id: str) -> dict:
    row = registry().current(region_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"لا منطقة مسجّلة بالمعرّف {region_id}")
    return row


@app.get("/api/v1/regions/{region_id}/packages")
def region_versions(region_id: str) -> dict:
    """كل إصدارات منطقة، الأحدث أولًا، والحالية معلَّمة.

    الحزمة المنشورة منتج مؤرَّخ: النسخة القديمة تبقى قابلة للتحميل والتحقق،
    وليست صفًا استُبدل وضاع.
    """
    rows = registry().versions(region_id)
    if not rows:
        raise HTTPException(status_code=404, detail=f"لا نسخة مسجّلة للمنطقة {region_id}")
    return {
        "regionId": region_id,
        "count": len(rows),
        "current": next((row["id"] for row in rows if row["isCurrent"]), None),
        "versions": [
            {
                "id": row["id"],
                "packageVersion": row["packageVersion"],
                "builtAt": row["builtAt"],
                "registeredAt": row["registeredAt"],
                "supersededAt": row["supersededAt"],
                "isCurrent": row["isCurrent"],
                "checksum": row["checksum"],
                "bytes": row["bytes"],
                "signerKeyId": row["signerKeyId"],
                "calibrationStatus": row["calibrationStatus"],
            }
            for row in rows
        ],
    }


@app.get("/api/v1/regions/{region_id}/packages/{selector}/download")
def download_version(region_id: str, selector: str) -> Response:
    """ملف نسخة بعينها: بالمعرّف أو برقم الإصدار أو بتاريخ البناء.

    التحقق قبل الإرسال: تجزئة الملف وتوقيعه. ما لا يطابق ما نُشر لا يُرسل.
    """
    record = registry().resolve(region_id, selector)
    check = registry().verify_record(record)
    if not check.get("ok"):
        raise HTTPException(
            status_code=409,
            detail=f"الحزمة لا تطابق ما نُشر: {check.get('reason')}",
        )
    body = registry().package_bytes(record)
    if body is None:
        raise HTTPException(status_code=409, detail="بايتات الحزمة غير موجودة لا في الملف ولا في الصف.")
    return Response(
        content=body,
        media_type="application/json",
        headers={
            "ETag": f'"{record["checksum"]}"',
            "X-Nabaa-Checksum": record["checksum"],
            "X-Nabaa-Signature": record["signature"] or "",
            "X-Nabaa-Signer": record["signerKeyId"] or "",
            "X-Nabaa-Version": record["packageVersion"],
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Disposition": f'attachment; filename="{region_id}-{record["packageVersion"]}.nabaa.json"',
        },
    )


@app.get("/api/v1/signing-key")
def signing_key() -> dict:
    """المفتاح العام الذي تُتحقق به الحزم. السر لا يخرج، والعام يُنشر."""
    from . import signing

    try:
        signer = signing.signer_from_env()
    except signing.SigningKeyMissing as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {
        "algorithm": "ed25519",
        "keyId": signer.key_id,
        "publicKey": signing.public_key_b64(signer),
        "signedOver": "sha256 hex of the package payload, ascii",
    }


@app.post("/api/v1/admin/packages/{region_id}/register")
def register_package(region_id: str, x_admin_token: str | None = Header(default=None)) -> dict:
    """يسجّل حزمة مبنية على القرص في السجل. النشر نفسه يفعله خط الإنتاج.

    هذه نقطة إدارية مساعدة: من يبني الحزمة على خادم آخر يحتاج طريقًا ليسجلها،
    ولا يفتح psql.
    """
    expected = os.environ.get("NABAA_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="التسجيل معطَّل: لم يُضبط NABAA_ADMIN_TOKEN.")
    if x_admin_token != expected:
        raise HTTPException(status_code=403, detail="رمز إداري غير صحيح")
    try:
        entry = repository().get(region_id)
    except PackageNotFound:
        raise HTTPException(status_code=404, detail=f"لا حزمة بالمعرّف {region_id}")
    try:
        return registry().register(entry.file)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@app.get("/api/v1/packages")
def list_packages() -> dict:
    entries = repository().list()
    return {"count": len(entries), "packages": entries}


@app.get("/api/v1/packages/{region_id}")
def get_package(region_id: str) -> dict:
    try:
        return repository().get(region_id).raw
    except PackageNotFound:
        raise HTTPException(status_code=404, detail=f"لا حزمة بالمعرّف {region_id}")


@app.get("/api/v1/packages/{region_id}/download")
def download_package(region_id: str) -> Response:
    try:
        body, digest = repository().read(region_id)
    except PackageNotFound:
        raise HTTPException(status_code=404, detail=f"لا حزمة بالمعرّف {region_id}")
    except ValueError as error:
        raise HTTPException(status_code=413, detail=str(error))
    return Response(
        content=body,
        media_type="application/json",
        headers={
            "ETag": f'"{digest}"',
            "Cache-Control": "public, max-age=3600",
            "Content-Disposition": f'attachment; filename="{region_id}.nabaa.json"',
        },
    )


# ---------------------------------------------------------------------------
# مساهمات الآبار: كل مساهمة تدخل منطقة الاستقبال فقط.
# ---------------------------------------------------------------------------
class ContributionIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    basin_id: str | None = None
    claimed_outcome: str = "unknown"
    depth_m: float | None = None
    static_level_m: float | None = None
    water_level_date: str | None = None
    yield_lps: float | None = None
    rock_type: str | None = None
    information_source: str | None = None
    salinity_tds_ec: float | None = None
    salinity_note: str | None = None
    drilled_on: str | None = None
    host_lithology: str | None = None
    coordinate_type: str = "unknown"
    elevation_m: float | None = None
    source: str | None = None
    notes: str | None = None
    contributor_ref: str | None = None


class VerifyIn(BaseModel):
    """جسم الاعتماد. أي حقل غير معروف يُرفض بدل أن يُتجاهل بصمت."""

    model_config = ConfigDict(extra="forbid")

    reviewer: str
    outcome: str
    verification: str = "witnessed"
    note: str | None = None
    # تصحيحات من→إلى تُطبَّق قبل بناء البئر المعتمد، وتُحفظ كما وصلت.
    corrections: list[dict[str, Any]] = Field(default_factory=list)


class RejectIn(BaseModel):
    """جسم الرفض: قرار صريح يخرج السجل من الانتظار ولا يجعله معتمدًا."""

    model_config = ConfigDict(extra="forbid")

    reviewer: str
    note: str | None = None
    corrections: list[dict[str, Any]] = Field(default_factory=list)


def _metres(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """مسافة دائرية عظمى بين نقطتين، بالمتر."""
    import math

    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 2 * 6_371_008.8 * math.asin(min(1.0, math.sqrt(h)))


@app.get("/api/v1/wells/approved")
def wells_approved() -> dict:
    """الآبار المعتمدة فقط: ما دخل الحساب. لا شيء في الانتظار يظهر هنا."""
    rows = []
    for well in wells_module.store().approved():
        rows.append(
            {
                "id": well["id"],
                "lat": well["lat"],
                "lon": well["lon"],
                "outcome": well["outcome"],
                "depthM": well.get("depth_m"),
                "waterDepthM": well.get("static_level_m"),
                "waterLevelDate": well.get("water_level_date"),
                "reviewedAt": well.get("verified_at"),
            }
        )
    return {"count": len(rows), "wells": rows}


@app.get("/api/v1/admin/wells/pending")
def wells_pending(x_admin_token: str | None = Header(default=None)) -> dict:
    """قائمة المراجعة: كل ما ينتظر قرار مشرف، بلا حساب."""
    expected = os.environ.get("NABAA_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="المراجعة معطَّلة: لم يُضبط NABAA_ADMIN_TOKEN.")
    if x_admin_token != expected:
        raise HTTPException(status_code=403, detail="رمز إداري غير صحيح")
    rows = []
    for contribution in wells_module.store().all():
        if contribution.status != "pending":
            continue
        rows.append(
            {
                "id": contribution.id,
                "lat": contribution.lat,
                "lon": contribution.lon,
                "outcome": contribution.claimed_outcome,
                "depth_m": contribution.depth_m,
                "static_level_m": contribution.static_level_m,
                "water_level_date": contribution.water_level_date,
                "yield_lps": contribution.yield_lps,
                "rock_type": contribution.rock_type,
                "information_source": contribution.information_source,
                "coordinate_type": contribution.coordinate_type,
                "source": contribution.source,
                "notes": contribution.notes,
            }
        )
    return {"count": len(rows), "pending": rows}


@app.get("/api/v1/wells/nearby")
def wells_nearby(lat: float, lon: float, radius_km: float = 5.0, limit: int = 20) -> dict:
    """سجلات ميدانية قريبة من نقطة، بالمسافة. حقائق من ملفنا، لا توقع.

    لا يُعاد أي حكم على المكان: تُعاد السجلات كما هي مع مصدرها وحالتها، والتطبيق
    يقول ما تقوله السجلات المحلية ولا يستنتج عمقًا.
    """
    radius_m = max(0.0, min(radius_km, 50.0)) * 1000
    store = wells_module.store()
    limit_n = max(1, min(limit, 50))
    # PostGIS يحسب المسافة على الكرة بـST_DWithin؛ متجر الملفات يحسبها في بايثون.
    if hasattr(store, "nearby"):
        rows = store.nearby(lat, lon, radius_m, limit_n)
    else:
        rows = []
        for contribution in store.all():
            # السجل المرفوض ليس بئرًا نعرضه على الخريطة: يبقى في شاشة المراجعة، لا في الطبقة.
            if contribution.status == "rejected":
                continue
            distance = _metres(lat, lon, contribution.lat, contribution.lon)
            if distance > radius_m:
                continue
            rows.append(
                {
                    "id": contribution.id,
                    "lat": contribution.lat,
                    "lon": contribution.lon,
                    "outcome": contribution.claimed_outcome,
                    "depth_m": contribution.depth_m,
                    "drilled_on": contribution.drilled_on,
                    "elevation_m": contribution.elevation_m,
                    "source": contribution.source,
                    "coordinate_type": contribution.coordinate_type,
                    "status": contribution.status,
                    "distance_m": round(distance, 1),
                }
            )
        rows.sort(key=lambda row: row["distance_m"])
        rows = rows[:limit_n]
    return {
        "radius_km": radius_km,
        "count": len(rows),
        "records": rows,
        "note": "سجلات ميدانية غير مراجعة حتى تُراجع. تُعرض كما هي، ولا تُستخدم لحساب أي درجة.",
    }


@app.post("/api/v1/wells/contribute", status_code=201)
def contribute(payload: ContributionIn, _: None = Depends(require_app_key)) -> dict:
    if payload.claimed_outcome not in wells_module.OUTCOMES:
        raise HTTPException(status_code=422, detail="نتيجة غير معروفة")
    if payload.coordinate_type not in wells_module.COORDINATE_TYPES:
        raise HTTPException(status_code=422, detail="نوع إسناد الإحداثيات غير معروف")
    try:
        contribution = wells_module.store().add(payload.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "id": contribution.id,
        "status": contribution.status,
        "note": "المساهمة في منطقة الاستقبال فقط، ولا تدخل أي حساب قبل مراجعة بشرية.",
    }


@app.post("/api/v1/admin/wells/{contribution_id}/verify")
def verify_well(
    contribution_id: int,
    payload: VerifyIn,
    x_admin_token: str | None = Header(default=None),
) -> dict:
    expected = os.environ.get("NABAA_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="التحقق الإداري معطَّل: لم يُضبط NABAA_ADMIN_TOKEN على الخدمة.",
        )
    if x_admin_token != expected:
        raise HTTPException(status_code=403, detail="رمز إداري غير صحيح")
    if payload.outcome not in wells_module.OUTCOMES or payload.outcome == "unknown":
        raise HTTPException(status_code=422, detail="التحقق يحتاج نتيجة معروفة، لا unknown")
    if payload.verification not in wells_module.VERIFICATIONS or payload.verification == "claim":
        raise HTTPException(
            status_code=422,
            detail="التحقق يحتاج درجة إثبات: witnessed أو documented، لا claim",
        )
    parsed = _parse_corrections(payload.corrections)
    try:
        result = wells_module.store().verify(
            contribution_id, payload.reviewer, payload.outcome, payload.verification, payload.note,
            corrections=parsed,
        )
    except BasinMissing as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="لا مساهمة بهذا المعرّف")
    contribution, well_id = result
    return {"id": contribution.id, "status": contribution.status, "well_id": well_id}


def _parse_corrections(raw: list[dict[str, Any]]) -> tuple[tuple[str, Any, Any], ...]:
    """يحوّل التصحيحات أو يرفض الطلب كله. لا يُتجاهل تصحيح لا يُفهم."""
    try:
        return tuple(wells_module.parse_correction(item) for item in raw)
    except wells_module.CorrectionError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/admin/wells/{contribution_id}/reject")
def reject_well(
    contribution_id: int,
    payload: RejectIn,
    x_admin_token: str | None = Header(default=None),
) -> dict:
    """رفض السجل: يخرج من قائمة الانتظار، ولا يدخل الآبار المعتمدة."""
    expected = os.environ.get("NABAA_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(
            status_code=503,
            detail="الرفض الإداري معطَّل: لم يُضبط NABAA_ADMIN_TOKEN على الخدمة.",
        )
    if x_admin_token != expected:
        raise HTTPException(status_code=403, detail="رمز إداري غير صحيح")
    parsed = _parse_corrections(payload.corrections)
    try:
        result = wells_module.store().reject(
            contribution_id, payload.reviewer, payload.note, corrections=parsed
        )
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="لا مساهمة بهذا المعرّف")
    return {"id": result.id, "status": result.status, "reviewer": result.reviewer}


class AmendIn(BaseModel):
    """تعديل جزئي لسجل في الانتظار. لا يقبل تغيير النتيجة ولا الموقع."""

    reviewer: str
    depth_m: float | None = None
    static_level_m: float | None = None
    water_level_date: str | None = None
    yield_lps: float | None = None
    rock_type: str | None = None
    information_source: str | None = None
    salinity_tds_ec: float | None = None
    salinity_note: str | None = None
    drilled_on: str | None = None
    elevation_m: float | None = None
    notes: str | None = None      # ملاحظة السجل نفسه
    note: str | None = None       # ملاحظة المراجعة


@app.patch("/api/v1/admin/wells/{contribution_id}")
def amend_well(
    contribution_id: int,
    payload: AmendIn,
    x_admin_token: str | None = Header(default=None),
) -> dict:
    expected = os.environ.get("NABAA_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="التعديل الإداري معطَّل: لم يُضبط NABAA_ADMIN_TOKEN.")
    if x_admin_token != expected:
        raise HTTPException(status_code=403, detail="رمز إداري غير صحيح")

    changes = {
        key: value
        for key, value in payload.model_dump().items()
        if key not in ("reviewer", "note") and value is not None
    }
    if not changes:
        raise HTTPException(status_code=422, detail="لا تغييرات في الطلب")
    try:
        updated = wells_module.store().amend(contribution_id, changes, payload.reviewer, payload.note)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))
    if updated is None:
        raise HTTPException(status_code=404, detail="لا مساهمة بهذا المعرّف")
    return {
        "id": updated.id,
        "status": updated.status,
        "depth_m": updated.depth_m,
        "drilled_on": updated.drilled_on,
        "static_level_m": updated.static_level_m,
        "water_level_date": updated.water_level_date,
        "yield_lps": updated.yield_lps,
        "rock_type": updated.rock_type,
        "information_source": updated.information_source,
        "salinity_tds_ec": updated.salinity_tds_ec,
        "salinity_note": updated.salinity_note,
        "elevation_m": updated.elevation_m,
        "notes": updated.notes,
        "reviewer": updated.reviewer,
        "reviewed_at": updated.reviewed_at,
    }


@app.get("/api/v1/packs/latest")
def packs_latest(basin: str) -> dict:
    """أحدث حزمة لحوض: المانيفست كاملًا، لأنه عقد البيانات الذي يقرأه التطبيق."""
    directory = settings.package_dir
    manifest_path = os.path.join(directory, f"{basin}.manifest.json")
    if not os.path.exists(manifest_path):
        raise HTTPException(status_code=404, detail=f"لا حزمة للحوض {basin}")
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    package_path = os.path.join(directory, manifest.get("package_version") and f"{basin}.nabaa.json")
    manifest["available"] = os.path.exists(package_path)
    manifest["download_url"] = f"/api/v1/packages/{basin}/download"
    return manifest


# ---------------------------------------------------------------------------
# طابور الاشتقاق: الطلب يضع صفًا ويعيد معرّفه، والعامل يبني ويسجّل.
# ---------------------------------------------------------------------------
class DeriveIn(BaseModel):
    """طلب بناء حزمة لمنطقة. لا شيء ثقيل هنا: هذا وصف المهمة فقط."""

    model_config = ConfigDict(extra="forbid")

    region_id: str = Field(min_length=1, max_length=64)
    name_ar: str | None = None
    tile: str = Field(default="N15E044", pattern=r"^[NS]\d{2}[EW]\d{3}$")
    west: float = Field(ge=-180, le=180)
    south: float = Field(ge=-90, le=90)
    east: float = Field(ge=-180, le=180)
    north: float = Field(ge=-90, le=90)
    width: int = Field(default=200, ge=8, le=600)
    height: int = Field(default=200, ge=8, le=600)
    fetch_dem: bool = True
    geology: str | None = Field(default=None, description="مسار GeoJSON لليثولوجيا، نسبيًا لجذر المستودع")


@app.post("/api/v1/admin/derive", status_code=202)
def queue_derive(payload: DeriveIn, x_admin_token: str | None = Header(default=None)) -> dict:
    """يضع مهمة بناء في الطابور. المعالجة في العامل لا في هذا الطلب."""
    expected = os.environ.get("NABAA_ADMIN_TOKEN")
    if not expected:
        raise HTTPException(status_code=503, detail="الاشتقاق معطَّل: لم يُضبط NABAA_ADMIN_TOKEN.")
    if x_admin_token != expected:
        raise HTTPException(status_code=403, detail="رمز إداري غير صحيح")
    if payload.west >= payload.east or payload.south >= payload.north:
        raise HTTPException(status_code=422, detail="النافذة غير صالحة: غرب < شرق وجنوب < شمال.")
    conn = db.connect()
    if conn is None:
        raise HTTPException(status_code=503, detail="الطابور يحتاج DATABASE_URL.")
    params = {
        "tile": payload.tile,
        "west": payload.west,
        "south": payload.south,
        "east": payload.east,
        "north": payload.north,
        "width": payload.width,
        "height": payload.height,
        "fetchDem": payload.fetch_dem,
        "nameAr": payload.name_ar or payload.region_id,
        "geology": payload.geology,
    }
    with conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO derive_job (region_id, params) VALUES (%s, %s::jsonb) RETURNING id",
            (payload.region_id, json.dumps(params, ensure_ascii=False)),
        )
        job_id = cur.fetchone()[0]
    return {
        "jobId": job_id,
        "status": "queued",
        "regionId": payload.region_id,
        "poll": f"/api/v1/derive/{job_id}",
    }


@app.get("/api/v1/derive/{job_id}")
def derive_status(job_id: int) -> dict:
    conn = db.connect()
    if conn is None:
        raise HTTPException(status_code=503, detail="الطابور يحتاج DATABASE_URL.")
    with conn, conn.cursor() as cur:
        cur.execute(
            """
            SELECT id, region_id, status, created_at, started_at, finished_at,
                   error, result, package_checksum, attempts
            FROM derive_job WHERE id = %s
            """,
            (job_id,),
        )
        row = cur.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"لا مهمة بالمعرّف {job_id}")
    keys = ("id", "regionId", "status", "createdAt", "startedAt", "finishedAt",
            "error", "result", "packageChecksum", "attempts")
    body = dict(zip(keys, row))
    for key in ("createdAt", "startedAt", "finishedAt"):
        value = body.get(key)
        body[key] = value.isoformat() if hasattr(value, "isoformat") else value
    return body


# ---------------------------------------------------------------------------
# الواجهة المبنية تُخدم من نفس الأصل: لا CORS ولا نطاق ثانٍ.
# التطبيق يستخدم hash routing، فلا يحتاج الخادم إلى rewrite لمسارات عميقة:
# كل ما يطلبه المتصفح هو / والأصول و/packages/*.
# ---------------------------------------------------------------------------
_static_dir = os.environ.get("NABAA_STATIC_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "dist"))
if os.path.isdir(_static_dir):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory=_static_dir, html=True), name="web")
