"""مشغّل المخطط: يطبّق schema.sql مرة واحدة، ثم الترحيلات المرقّمة بالترتيب.

المبدأ: نفس الملفات التي تُنفَّذ يدويًا بـpsql هي التي تنفّذها الخدمة، فلا يوجد
مخططان يفترقان. كل ترحيل يُسجَّل في schema_migration بمعرّفه، وإعادة التشغيل
لا تعيد تطبيقه.

الترحيلات تُنفَّذ في autocommit لأن `ALTER TYPE ... ADD VALUE` لا يعمل داخل
معاملة (PostgreSQL 16).
"""

from __future__ import annotations

import os
from typing import Any

SQL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sql")
SCHEMA_PATH = os.path.join(SQL_DIR, "schema.sql")
MIGRATIONS_DIR = os.path.join(SQL_DIR, "migrations")

TRACKING_TABLE = """
CREATE TABLE IF NOT EXISTS schema_migration (
    version    text PRIMARY KEY,
    applied_at timestamptz NOT NULL DEFAULT now()
);
"""


def migration_files() -> list[str]:
    if not os.path.isdir(MIGRATIONS_DIR):
        return []
    return sorted(
        os.path.join(MIGRATIONS_DIR, name)
        for name in os.listdir(MIGRATIONS_DIR)
        if name.endswith(".sql")
    )


def _run_sql(conn: Any, sql: str) -> None:
    with conn.cursor() as cur:
        cur.execute(sql)


def _run_script(conn: Any, path: str) -> None:
    with open(path, encoding="utf-8") as handle:
        _run_sql(conn, handle.read())


def apply_schema(conn: Any) -> dict[str, Any]:
    """يطبّق المخطط الأساسي إن لم يكن مطبّقًا، ثم كل ترحيل لم يُسجَّل بعد.

    conn: اتصال psycopg مفتوح بوضع autocommit.
    يعيد ما حدث، ليُطبع في سجل التشغيل بدل أن يكون أثرًا صامتًا.
    """
    applied: list[str] = []
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass('public.well')")
        base_exists = cur.fetchone()[0] is not None
    if not base_exists:
        _run_script(conn, SCHEMA_PATH)
        applied.append("schema.sql")

    _run_sql(conn, TRACKING_TABLE)
    with conn.cursor() as cur:
        cur.execute("SELECT version FROM schema_migration")
        done = {row[0] for row in cur.fetchall()}
    for path in migration_files():
        version = os.path.basename(path)
        if version in done:
            continue
        _run_script(conn, path)
        with conn.cursor() as cur:
            cur.execute("INSERT INTO schema_migration (version) VALUES (%s)", (version,))
        applied.append(version)
    return {"baseCreated": not base_exists, "applied": applied}
