"""متجر الآبار على PostGIS: نفس واجهة FileStore، لكن الصفوف في قاعدة البيانات.

لماذا هذا الملف: مخطط backend/sql/schema.sql كان مكتوبًا وموثّقًا وغير منفَّذ.
المساهمات كانت تُحفظ في ملف JSON، فالـAPI يقول PostGIS والتخزين ملف. هنا يُغلق
ذلك: كل مساهمة تدخل well_staging بهندسة Point، ولا تدخل well إلا بعد قرار مشرف،
وكل استعلام قرب يُحسب بـPostGIS لا بحساب دوائر في بايثون.

قاعدة الترقية: البئر المعتمد يُنسب إلى حوض موجود. الحوض يُنشأ عند نشر حزمة له
(pipeline publish). مساهمة بلا حوض معروف لا تُرقّى، وتُرفض برسالة صريحة، لأن بئرًا
بلا حوض لا تدخل حسابًا ولا معايرة.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import pgschema
from .config import settings
from .wells import OUTCOMES, VERIFICATIONS, Contribution

STAGING_FIELDS = (
    "basin_id",
    "claimed_outcome",
    "depth_m",
    "static_level_m",
    "water_level_date",
    "yield_lps",
    "rock_type",
    "information_source",
    "salinity_tds_ec",
    "salinity_note",
    "drilled_on",
    "host_lithology",
    "coordinate_type",
    "elevation_m",
    "source",
    "notes",
    "contributor_ref",
)

AMENDABLE = (
    "depth_m",
    "static_level_m",
    "water_level_date",
    "yield_lps",
    "rock_type",
    "information_source",
    "salinity_tds_ec",
    "salinity_note",
    "drilled_on",
    "elevation_m",
    "notes",
)


def _iso(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.replace(microsecond=0).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return _iso(value)


class BasinMissing(ValueError):
    """ترقية بئر بلا حوض معروف: خطأ في ترتيب التشغيل، لا في البيانات."""


class UnknownBasin(ValueError):
    """مساهمة تشير إلى حوض غير منشور. تُرفض برسالة، لا بانتهاك مفتاح أجنبي."""


def _row_to_contribution(row: dict[str, Any]) -> Contribution:
    return Contribution(
        id=row["id"],
        lat=float(row["lat"]),
        lon=float(row["lon"]),
        basin_id=row.get("basin_id"),
        claimed_outcome=row.get("claimed_outcome") or "unknown",
        depth_m=_plain(row.get("depth_m")),
        static_level_m=_plain(row.get("static_level_m")),
        water_level_date=_iso(row.get("water_level_date")),
        yield_lps=_plain(row.get("yield_lps")),
        rock_type=row.get("rock_type"),
        information_source=row.get("information_source"),
        salinity_tds_ec=_plain(row.get("salinity_tds_ec")),
        salinity_note=row.get("salinity_note"),
        drilled_on=_iso(row.get("drilled_on")),
        host_lithology=row.get("host_lithology"),
        coordinate_type=row.get("coordinate_type") or "unknown",
        elevation_m=_plain(row.get("elevation_m")),
        source=row.get("source"),
        notes=row.get("notes"),
        contributor_ref=row.get("contributor_ref"),
        status=row.get("status") or "pending",
        reviewer=row.get("reviewer"),
        reviewed_at=_iso(row.get("reviewed_at")),
        review_note=row.get("review_note"),
        promoted_well_id=row.get("promoted_well_id"),
        corrections=list(row.get("corrections") or []),
        created_at=_iso(row.get("created_at")),
    )


SELECT_STAGING = """
SELECT id, ST_Y(geom) AS lat, ST_X(geom) AS lon, basin_id, claimed_outcome,
       depth_m, static_level_m, water_level_date, yield_lps, rock_type,
       information_source, salinity_tds_ec, salinity_note, drilled_on,
       host_lithology, coordinate_type, elevation_m, source, notes,
       contributor_ref, status, reviewer, reviewed_at, review_note,
       promoted_well_id, corrections, created_at
FROM well_staging
"""


class PostgisStore:
    """متجر المساهمات والآبار المعتمدة في PostGIS."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or settings.database_url
        if not self.database_url:
            raise RuntimeError("PostgisStore يحتاج DATABASE_URL")

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self.database_url, connect_timeout=5, autocommit=True)

    def ensure_schema(self) -> dict[str, Any]:
        with self._connect() as conn:
            return pgschema.apply_schema(conn)

    # -- قراءة ------------------------------------------------------------
    def all(self) -> list[Contribution]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT_STAGING + " ORDER BY id")
            return [_row_to_contribution(row) for row in cur.fetchall()]

    def get(self, contribution_id: int) -> Contribution | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT_STAGING + " WHERE id = %s", (contribution_id,))
            row = cur.fetchone()
            return _row_to_contribution(row) if row else None

    def approved(self) -> list[dict[str, Any]]:
        """الآبار المعتمدة فقط، من جدول well لا من منطقة الاستقبال."""
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, ST_Y(geom) AS lat, ST_X(geom) AS lon, basin_id, outcome,
                       depth_m, static_level_m, water_level_date, yield_lps,
                       rock_type, information_source, salinity_tds_ec, salinity_note,
                       host_lithology, coordinate_type, elevation_m, source,
                       verified_by, verified_at, corrections
                FROM well
                WHERE verification IN ('witnessed', 'documented')
                ORDER BY id
                """
            )
            return [
                {key: _plain(value) for key, value in row.items()}
                for row in cur.fetchall()
            ]

    def nearby(self, lat: float, lon: float, radius_m: float, limit: int) -> list[dict[str, Any]]:
        """سجلات قريبة، والمسافة يحسبها PostGIS على الكرة لا بايثون."""
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, ST_Y(geom) AS lat, ST_X(geom) AS lon, claimed_outcome,
                       depth_m, drilled_on, elevation_m, source, coordinate_type,
                       status,
                       ST_Distance(geom::geography,
                                   ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography) AS distance_m
                FROM well_staging
                WHERE status <> 'rejected'
                  AND ST_DWithin(geom::geography,
                                 ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography, %s)
                ORDER BY distance_m
                LIMIT %s
                """,
                (lon, lat, lon, lat, radius_m, limit),
            )
            rows = []
            for row in cur.fetchall():
                item = {key: _plain(value) for key, value in row.items()}
                item["distance_m"] = round(float(row["distance_m"]), 1)
                rows.append(item)
            return rows

    # -- كتابة ------------------------------------------------------------
    def add(self, payload: dict[str, Any]) -> Contribution:
        values = {name: payload.get(name) for name in STAGING_FIELDS}
        values["claimed_outcome"] = values.get("claimed_outcome") or "unknown"
        values["coordinate_type"] = values.get("coordinate_type") or "unknown"
        if values.get("basin_id"):
            with self._connect() as conn, conn.cursor() as cur:
                cur.execute("SELECT 1 FROM basin WHERE basin_id = %s", (values["basin_id"],))
                if cur.fetchone() is None:
                    raise UnknownBasin(
                        f"لا حوض بالمعرّف {values['basin_id']}. الحوض يُنشأ بنشر حزمة له؛ "
                        "أرسل المساهمة بلا حوض أو بعد النشر."
                    )
        columns = ", ".join(values)
        placeholders = ", ".join(f"%({name})s" for name in values)
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                f"""
                INSERT INTO well_staging ({columns}, geom)
                VALUES ({placeholders}, ST_SetSRID(ST_MakePoint(%(lon)s, %(lat)s), 4326))
                RETURNING id
                """,
                {**values, "lat": payload["lat"], "lon": payload["lon"]},
            )
            new_id = cur.fetchone()["id"]
        contribution = self.get(new_id)
        if contribution is None:  # pragma: no cover - لا يحدث إلا مع اتصال سقط
            raise RuntimeError("المساهمة كُتبت ولم تُقرأ")
        return contribution

    def _apply_corrections(
        self,
        cur: psycopg.Cursor,
        contribution_id: int,
        reviewer: str,
        corrections: tuple[tuple[str, Any, Any], ...],
        current: dict[str, Any],
    ) -> list[dict[str, Any]]:
        applied: list[dict[str, Any]] = []
        for field_name, before, after in corrections:
            column = "claimed_outcome" if field_name == "outcome" else field_name
            stored_before = _plain(current.get(column))
            applied.append(
                {
                    "field": field_name,
                    "from": stored_before,
                    "to": after,
                    "reviewer": reviewer,
                    "at": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
                }
            )
            current[column] = after
            cur.execute(
                f"UPDATE well_staging SET {column} = %s WHERE id = %s",
                (after, contribution_id),
            )
        if applied:
            cur.execute(
                "UPDATE well_staging SET corrections = corrections || %s::jsonb WHERE id = %s",
                (Jsonb(applied), contribution_id),
            )
        return applied

    def verify(
        self,
        contribution_id: int,
        reviewer: str,
        outcome: str,
        verification: str,
        note: str | None,
        corrections: tuple[tuple[str, Any, Any], ...] = (),
    ) -> tuple[Contribution, int] | None:
        if outcome not in OUTCOMES or outcome == "unknown":
            raise ValueError("التحقق يحتاج نتيجة معروفة")
        if verification not in VERIFICATIONS or verification == "claim":
            raise ValueError("التحقق يحتاج witnessed أو documented")
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT_STAGING + " WHERE id = %s FOR UPDATE", (contribution_id,))
            row = cur.fetchone()
            if row is None:
                return None
            current = dict(row)
            applied = self._apply_corrections(
                cur, contribution_id, reviewer, corrections, current
            )
            effective_outcome = current.get("claimed_outcome") or outcome
            basin_id = current.get("basin_id")
            if not basin_id:
                raise BasinMissing(
                    "المساهمة بلا حوض، ولا تُرقّى بئرًا بلا حوض. الحوض يُنشأ بنشر حزمة له."
                )
            cur.execute("SELECT 1 FROM basin WHERE basin_id = %s", (basin_id,))
            if cur.fetchone() is None:
                raise BasinMissing(
                    f"لا حوض بالمعرّف {basin_id} في قاعدة البيانات. "
                    "انشر حزمة له أولًا (pipeline publish) ثم أعد المحاولة."
                )
            cur.execute(
                """
                INSERT INTO well (
                    basin_id, geom, outcome, verification, depth_m, static_level_m,
                    water_level_date, yield_lps, drilled_on, host_lithology, notes,
                    source, verified_by, rock_type, information_source,
                    salinity_tds_ec, salinity_note, corrections
                ) VALUES (
                    %(basin_id)s, %(geom)s, %(outcome)s, %(verification)s, %(depth_m)s,
                    %(static_level_m)s, %(water_level_date)s, %(yield_lps)s,
                    %(drilled_on)s, %(host_lithology)s, %(notes)s, 'contribution',
                    %(reviewer)s, %(rock_type)s, %(information_source)s,
                    %(salinity_tds_ec)s, %(salinity_note)s, %(corrections)s
                )
                RETURNING id
                """,
                {
                    "basin_id": basin_id,
                    "geom": self._geom_wkt(current),
                    "outcome": effective_outcome,
                    "verification": verification,
                    "depth_m": current.get("depth_m"),
                    "static_level_m": current.get("static_level_m"),
                    "water_level_date": current.get("water_level_date"),
                    "yield_lps": current.get("yield_lps"),
                    "drilled_on": current.get("drilled_on"),
                    "host_lithology": current.get("host_lithology"),
                    "notes": current.get("notes"),
                    "reviewer": reviewer,
                    "rock_type": current.get("rock_type"),
                    "information_source": current.get("information_source"),
                    "salinity_tds_ec": current.get("salinity_tds_ec"),
                    "salinity_note": current.get("salinity_note"),
                    "corrections": Jsonb(applied),
                },
            )
            well_id = cur.fetchone()["id"]
            cur.execute(
                """
                UPDATE well_staging
                SET status = 'verified', reviewer = %s, reviewed_at = now(),
                    review_note = %s, promoted_well_id = %s, updated_at = now()
                WHERE id = %s
                """,
                (reviewer, note, well_id, contribution_id),
            )
        contribution = self.get(contribution_id)
        if contribution is None:  # pragma: no cover
            raise RuntimeError("المساهمة اختفت بعد الترقية")
        return contribution, well_id

    @staticmethod
    def _geom_wkt(row: dict[str, Any]) -> str:
        return f"SRID=4326;POINT({row['lon']} {row['lat']})"

    def reject(
        self,
        contribution_id: int,
        reviewer: str,
        note: str | None,
        corrections: tuple[tuple[str, Any, Any], ...] = (),
    ) -> Contribution | None:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT_STAGING + " WHERE id = %s FOR UPDATE", (contribution_id,))
            row = cur.fetchone()
            if row is None:
                return None
            if row["status"] != "pending":
                raise ValueError("لا يُرفض سجل بعد قرار فيه.")
            current = dict(row)
            self._apply_corrections(cur, contribution_id, reviewer, corrections, current)
            cur.execute(
                """
                UPDATE well_staging
                SET status = 'rejected', reviewer = %s, reviewed_at = now(),
                    review_note = %s, updated_at = now()
                WHERE id = %s
                """,
                (reviewer, note, contribution_id),
            )
        return self.get(contribution_id)

    def amend(
        self,
        contribution_id: int,
        changes: dict[str, Any],
        reviewer: str,
        note: str | None,
    ) -> Contribution | None:
        unknown = [key for key in changes if key not in AMENDABLE]
        if unknown:
            raise ValueError(f"حقل غير قابل للتعديل: {unknown[0]}")
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(SELECT_STAGING + " WHERE id = %s FOR UPDATE", (contribution_id,))
            row = cur.fetchone()
            if row is None:
                return None
            if row["status"] != "pending":
                raise ValueError("لا يُعدَّل سجل بعد مراجعته؛ أنشئ سجلًا جديدًا بدلًا منه.")
            assignments = ", ".join(f"{key} = %s" for key in changes)
            params = list(changes.values())
            cur.execute(
                f"""
                UPDATE well_staging
                SET {assignments}, reviewer = %s, reviewed_at = now(),
                    review_note = COALESCE(%s, review_note), updated_at = now()
                WHERE id = %s
                """,
                (*params, reviewer, note, contribution_id),
            )
        return self.get(contribution_id)

    def counts(self) -> dict[str, int]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    (SELECT count(*) FROM well_staging) AS contributions,
                    (SELECT count(*) FROM well_staging WHERE status = 'pending') AS pending,
                    (SELECT count(*) FROM well
                     WHERE verification IN ('witnessed', 'documented')) AS verified_wells
                """
            )
            contributions, pending, verified = cur.fetchone()
        return {
            "contributions": int(contributions),
            "pending": int(pending),
            "verified_wells": int(verified),
        }
