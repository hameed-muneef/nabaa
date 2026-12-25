"""خدمة نبع: سطح API واحد للحزم، ولا شيء ثقيل يُحسب في مسار الطلب."""

from __future__ import annotations

import json
import os

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from fastapi.responses import Response

from . import db
from .config import settings
from . import wells as wells_module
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



def repository() -> PackageRepository:
    return PackageRepository(settings.package_dir, settings.max_package_bytes)


@app.get("/healthz")
def healthz() -> dict:
    repo = repository()
    return {
        "status": "ok",
        "apiVersion": API_VERSION,
        "packages": len(repo.list()),
        "packageDir": repo.package_dir,
        "database": db.health(),
    }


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
    rows = []
    for contribution in wells_module.store().all():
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
    return {
        "radius_km": radius_km,
        "count": len(rows),
        "records": rows[: max(1, min(limit, 50))],
        "note": "سجلات ميدانية غير مراجعة حتى تُراجع. تُعرض كما هي، ولا تُستخدم لحساب أي درجة.",
    }


@app.post("/api/v1/wells/contribute", status_code=201)
def contribute(payload: ContributionIn) -> dict:
    if payload.claimed_outcome not in wells_module.OUTCOMES:
        raise HTTPException(status_code=422, detail="نتيجة غير معروفة")
    if payload.coordinate_type not in wells_module.COORDINATE_TYPES:
        raise HTTPException(status_code=422, detail="نوع إسناد الإحداثيات غير معروف")
    contribution = wells_module.store().add(payload.model_dump())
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
    result = wells_module.store().verify(
        contribution_id, payload.reviewer, payload.outcome, payload.verification, payload.note,
        corrections=parsed,
    )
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
