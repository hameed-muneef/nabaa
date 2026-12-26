"""اتصال PostGIS اختياري. غياب DATABASE_URL ليس عطلًا: الخدمة تخدم الحزم من القرص."""

from __future__ import annotations

from typing import Any

from .config import settings

# المخطط الوحيد هو backend/sql/schema.sql مع ترحيلاته، ويطبّقه pgschema.
# كان هنا مخطط ثانٍ بأسماء مختلفة (region_package بدل region_pack) ولا ينفّذه
# أحد، فكان أوضح حذفه من إبقائه مخططان يفترقان.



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
