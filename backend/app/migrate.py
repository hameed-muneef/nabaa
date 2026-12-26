"""تطبيق المخطط: نقطة دخول لخطوة ما قبل النشر.

    PYTHONPATH=backend DATABASE_URL=... python -m app.migrate

يطبّق schema.sql مرة واحدة ثم كل ترحيل لم يُسجَّل، ويطبع ما فعله، ويخرج بخطأ
إن فشل شيء. على Render هذه هي preDeployCommand: لا يُطلق إصدار جديد على قاعدة
مخطّطها قديم.

ملاحظة PostGIS: أول سطر في schema.sql هو CREATE EXTENSION IF NOT EXISTS postgis،
وقبل أي عمود geometry. على قاعدة مُدارة هذا هو الموضع الصحيح والوحيد: الامتداد
يُنشأ قبل أول DDL يستخدمه، لا بعده.
"""

from __future__ import annotations

import json
import sys

import psycopg

from . import pgschema
from .config import settings


def main() -> int:
    if not settings.database_url:
        print("DATABASE_URL غير مضبوط: لا شيء يُطبَّق.", file=sys.stderr)
        return 2
    with psycopg.connect(settings.database_url, connect_timeout=10, autocommit=True) as conn:
        result = pgschema.apply_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SELECT postgis_version()")
            postgis = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM schema_migration")
            applied_total = cur.fetchone()[0]
    print(json.dumps({**result, "postgis": postgis, "migrationsRecorded": applied_total},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
