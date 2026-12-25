"""خدمة نبع: سطح API واحد للحزم، ولا شيء ثقيل يُحسب في مسار الطلب."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.responses import Response

from . import db
from .config import settings
from .repository import PackageNotFound, PackageRepository

API_VERSION = "v1"

app = FastAPI(
    title="نبع — خدمة حزم المناطق",
    version="0.1.0",
    description="تخدم حزم المناطق التي يبنيها خط الإنتاج، ولا تحسب شيئًا في مسار الطلب.",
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
