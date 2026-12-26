"""حلقة العامل: تسحب مهمة اشتقاق من الطابور، تبني الحزمة بخط الإنتاج، تسجّلها.

هذا هو الجسر الذي كان ناقصًا: الطابور في قاعدة البيانات، والبناء في خط الإنتاج،
والسجل في region_pack. الـAPI لا ينفّذ أيًا من ذلك في مسار الطلب؛ يضع صفًا ويعيد
معرّفه، والحلقة تفعل الباقي.

السحب بـFOR UPDATE SKIP LOCKED: عاملان لا يأخذان المهمة نفسها، وعامل بطيء لا
يوقف الآخرين.

التشغيل:
    PYTHONPATH=backend python -m app.worker.loop --once
    PYTHONPATH=backend python -m app.worker.loop            # يستمر
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

import psycopg
from psycopg.rows import dict_row

from ..config import settings
from ..registry import PostgisRegistry
from .tasks import derive_region


def _connect() -> psycopg.Connection:
    return psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True)


def claim(conn: psycopg.Connection) -> dict[str, Any] | None:
    """يأخذ مهمة واحدة في الانتظار ويعلّمها running. يعيد None إن لم توجد."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE derive_job
            SET status = 'running', started_at = now(), attempts = attempts + 1
            WHERE id = (
                SELECT id FROM derive_job
                WHERE status = 'queued'
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING id, region_id, params, attempts
            """
        )
        return cur.fetchone()


def finish(conn: psycopg.Connection, job_id: int, *, status: str,
           result: dict[str, Any] | None = None, error: str | None = None,
           checksum: str | None = None) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE derive_job
            SET status = %s, finished_at = now(), result = %s, error = %s,
                package_checksum = %s
            WHERE id = %s
            """,
            (
                status,
                json.dumps(result, ensure_ascii=False) if result is not None else None,
                error,
                checksum,
                job_id,
            ),
        )


def run_one(conn: psycopg.Connection) -> dict[str, Any] | None:
    job = claim(conn)
    if job is None:
        return None
    params = job["params"] or {}
    try:
        outcome = derive_region(
            region_id=job["region_id"],
            tile=params.get("tile", "N15E044"),
            west=float(params["west"]),
            south=float(params["south"]),
            east=float(params["east"]),
            north=float(params["north"]),
            name_ar=params.get("nameAr") or job["region_id"],
            width=int(params.get("width", 200)),
            height=int(params.get("height", 200)),
            fetch_dem=bool(params.get("fetchDem", True)),
            geology=params.get("geology"),
        )
        if outcome.get("status") != "done":
            finish(conn, job["id"], status="failed", error=outcome.get("error", "فشل بلا رسالة"))
            return {**job, "status": "failed"}
        # التسجيل في السجل: المهمة لا تنتهي بملف على القرص فقط.
        package_path = os.path.join(settings.package_dir, f"{job['region_id']}.nabaa.json")
        registered = PostgisRegistry().register(package_path)
        # النتيجة تحمل ما بُني وما سُجّل: إحصاءات البناء وتجزئة الحزمة معًا،
        # فمن يقرأ المهمة بعد أسبوع يعرف ماذا خرج منها بلا فتح السجلات.
        finish(conn, job["id"], status="done",
               result={**registered, "stats": outcome.get("stats")},
               checksum=registered["checksum"])
        return {**job, "status": "done", "checksum": registered["checksum"]}
    except Exception as error:  # noqa: BLE001 - الفشل يُسجَّل على المهمة لا يُبتلع
        finish(conn, job["id"], status="failed", error=f"{type(error).__name__}: {error}")
        return {**job, "status": "failed", "error": str(error)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nabaa-worker")
    parser.add_argument("--once", action="store_true", help="يعالج ما في الطابور ثم يخرج")
    parser.add_argument("--interval", type=float, default=2.0, help="ثواني الانتظار بين السحبات")
    args = parser.parse_args(argv)
    if not settings.database_url:
        print("DATABASE_URL غير مضبوط: العامل لا يعمل بلا قاعدة.", file=sys.stderr)
        return 2
    conn = _connect()
    handled = 0
    while True:
        result = run_one(conn)
        if result is None:
            if args.once:
                break
            time.sleep(args.interval)
            continue
        handled += 1
        print(json.dumps({"job": result}, ensure_ascii=False), flush=True)
        if args.once:
            continue
    print(json.dumps({"handled": handled}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
