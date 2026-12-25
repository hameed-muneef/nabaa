"""اتصال PostGIS اختياري. غياب DATABASE_URL ليس عطلًا: الخدمة تخدم الحزم من القرص."""

from __future__ import annotations

from typing import Any

from .config import settings

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS region_package (
    region_id       text PRIMARY KEY,
    region_name_ar  text NOT NULL,
    system          text NOT NULL,
    package_version text NOT NULL,
    checksum        text NOT NULL,
    bytes           bigint NOT NULL,
    built_at        timestamptz NOT NULL,
    bbox            geometry(Polygon, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS derive_job (
    id          bigserial PRIMARY KEY,
    region_id   text NOT NULL,
    status      text NOT NULL DEFAULT 'queued',
    created_at  timestamptz NOT NULL DEFAULT now(),
    started_at  timestamptz,
    finished_at timestamptz,
    error       text
);
"""


def connect() -> Any | None:
    """يفتح اتصالًا إن كان DATABASE_URL مضبوطًا، وإلا يعيد None."""
    if not settings.database_url:
        return None
    import psycopg  # يُستورد هنا كي لا تحتاجه الاختبارات

    return psycopg.connect(settings.database_url, connect_timeout=3)


def health() -> dict[str, Any]:
    if not settings.database_url:
        return {"configured": False, "reachable": None}
    try:
        with connect() as conn:  # type: ignore[union-attr]
            with conn.cursor() as cur:
                cur.execute("SELECT postgis_version()")
                version = cur.fetchone()[0]
        return {"configured": True, "reachable": True, "postgis": version}
    except Exception as error:  # noqa: BLE001 - الحالة تُبلَّغ كما هي
        return {"configured": True, "reachable": False, "error": str(error)}
