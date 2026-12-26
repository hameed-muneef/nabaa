"""حلقة العامل: تسحب مهمة اشتقاق من الطابور، تبني الحزمة بخط الإنتاج، تسجّلها.

هذا هو الجسر الذي كان ناقصًا: الطابور في قاعدة البيانات، والبناء في خط الإنتاج،
والسجل في region_pack. الـAPI لا ينفّذ أيًا من ذلك في مسار الطلب؛ يضع صفًا ويعيد
معرّفه، والحلقة تفعل الباقي.

السياسة، لأن الطابور بلا سياسة ليس طابورًا:
- سحب بـFOR UPDATE SKIP LOCKED: عاملان لا يأخذان المهمة نفسها.
- مهلة قصوى لكل محاولة (timeout_seconds، افتراضيًا 900 ثانية). العملية تُقتل عندها.
- إعادة بمهلة متزايدة: 30 ثانية × مربع رقم المحاولة، حتى max_attempts.
- بعد آخر محاولة تصبح failed نهائيًا، والخطأ محفوظ في الصف لا في سجل العامل.
- مهمة بقيت running أطول من ضعف مهلتها (عامل مات في منتصفها) تُعاد إلى الطابور
  أو تُعلَّم failed، فلا تبقى معلّقة إلى الأبد.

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
from datetime import datetime, timedelta, timezone
from typing import Any

import psycopg
from psycopg.rows import dict_row

from ..config import settings
from ..registry import PostgisRegistry
from .tasks import derive_region

BACKOFF_BASE_SECONDS = 30


def _connect() -> psycopg.Connection:
    return psycopg.connect(settings.database_url, connect_timeout=5, autocommit=True)


def requeue_stale(conn: psycopg.Connection) -> list[int]:
    """يعيد مهامًا مات عاملها في منتصفها. بلا هذا تبقى running إلى الأبد."""
    with conn.cursor() as cur:
        cur.execute(
            """
            UPDATE derive_job
            SET status = CASE WHEN attempts >= max_attempts THEN 'failed' ELSE 'queued' END,
                next_attempt_at = now(),
                finished_at = CASE WHEN attempts >= max_attempts THEN now() ELSE NULL END,
                last_error = COALESCE(last_error, 'انقطعت المحاولة: العامل توقف قبل أن يسجّل نتيجة')
            WHERE status = 'running'
              AND started_at < now() - (timeout_seconds * 2) * interval '1 second'
            RETURNING id
            """
        )
        return [row[0] for row in cur.fetchall()]


def claim(conn: psycopg.Connection) -> dict[str, Any] | None:
    """يأخذ مهمة واحدة جاهزة ويعلّمها running. يعيد None إن لم توجد."""
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            UPDATE derive_job
            SET status = 'running', started_at = now(), attempts = attempts + 1
            WHERE id = (
                SELECT id FROM derive_job
                WHERE status = 'queued' AND next_attempt_at <= now()
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            RETURNING id, region_id, params, attempts, max_attempts, timeout_seconds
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
                last_error = %s, package_checksum = %s
            WHERE id = %s
            """,
            (
                status,
                json.dumps(result, ensure_ascii=False) if result is not None else None,
                error,
                error,
                checksum,
                job_id,
            ),
        )


def fail_or_retry(conn: psycopg.Connection, job: dict[str, Any], message: str) -> dict[str, Any]:
    """قرار الفشل: إعادة إن بقي محاولات، وإلا failed نهائي. لا صف يبقى بلا حالة."""
    attempts = int(job["attempts"])
    max_attempts = int(job["max_attempts"])
    if attempts < max_attempts:
        delay = BACKOFF_BASE_SECONDS * attempts * attempts
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE derive_job
                SET status = 'queued', next_attempt_at = now() + %s * interval '1 second',
                    last_error = %s, error = %s
                WHERE id = %s
                """,
                (delay, message, message, job["id"]),
            )
        return {**job, "status": "queued", "retryInSeconds": delay, "error": message}
    finish(conn, job["id"], status="failed", error=message)
    return {**job, "status": "failed", "error": message}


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
            timeout_seconds=int(job["timeout_seconds"]),
        )
        if outcome.get("status") != "done":
            return fail_or_retry(conn, job, outcome.get("error", "فشل بلا رسالة"))
        # التسجيل في السجل: المهمة لا تنتهي بملف على القرص فقط.
        package_path = os.path.join(settings.package_dir, f"{job['region_id']}.nabaa.json")
        registered = PostgisRegistry().register(package_path)
        # النتيجة تحمل ما بُني وما سُجّل: إحصاءات البناء وتجزئة الحزمة معًا،
        # فمن يقرأ المهمة بعد أسبوع يعرف ماذا خرج منها بلا فتح السجلات.
        finish(conn, job["id"], status="done",
               result={**registered, "stats": outcome.get("stats")},
               checksum=registered["checksum"])
        return {**job, "status": "done", "checksum": registered["checksum"],
                "signerKeyId": registered.get("signerKeyId")}
    except Exception as error:  # noqa: BLE001 - الفشل يُسجَّل على المهمة لا يُبتلع
        return fail_or_retry(conn, job, f"{type(error).__name__}: {error}")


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
        reclaimed = requeue_stale(conn)
        if reclaimed:
            print(json.dumps({"requeuedStale": reclaimed}, ensure_ascii=False), flush=True)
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
