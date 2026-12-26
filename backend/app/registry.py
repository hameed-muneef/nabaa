"""سجل الحزم في PostGIS: أي حزمة هي الحالية لمنطقة، ومن أي مصدر، وبتجزئتها.

قبل هذا الملف كان خط الإنتاج يكتب ملفًا على القرص وينتهي دوره، والـAPI يقرأ
index.json. فلم يكن في قاعدة البيانات أي أثر لما نُشر: لا نسخة، ولا تجزئة، ولا
تاريخ تحديث طبقة. جدول region_pack كان في المخطط ولا يكتب فيه أحد.

هنا يُغلق ذلك: النشر يتحقق من تجزئة الحزمة، ويكتب صفًا واحدًا حالياً لكل منطقة،
بحدود هندسية حقيقية (geometry) ودقة كل طبقة وتاريخ مصدرها.

قاعدة التجزئة نفسها في ثلاثة أماكن، وهي واحدة: `serialize` هنا،
و`pipeline/nabaa_pipeline/package.py`، و`src/data/sha256.ts`. اختبار
`backend/tests/test_postgis.py::test_checksum_matches_pipeline` يثبت أنها تتفق.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

from . import pgschema
from .config import settings

# نفس التطبيع: JavaScript يكتب 1 وبايثون يكتب 1.0، والتجزئة على النص نفسه.
_TRAILING_ZERO = re.compile(r"(?<=[0-9])\.0(?=[,\]}:])")

METRES_PER_DEGREE = 111_320.0


class RegistryUnavailable(RuntimeError):
    """لا DATABASE_URL: السجل غير مهيّأ. ليست جريمة، لكن يجب أن تُقال."""


def serialize(payload: dict[str, Any]) -> str:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return _TRAILING_ZERO.sub("", body)


def checksum_of(payload: dict[str, Any]) -> str:
    return hashlib.sha256(serialize(payload).encode("utf-8")).hexdigest()


def _layer_freshness(payload: dict[str, Any]) -> dict[str, Any]:
    return {
        layer["key"]: {
            "sourceDate": layer.get("sourceDate"),
            "source": layer.get("source"),
            "kind": layer.get("kind"),
        }
        for layer in payload.get("layers", [])
    }


def _resolution(payload: dict[str, Any]) -> dict[str, Any]:
    """دقة كل طبقة بالأمتار. كلها من شبكة الحزمة نفسها، ولا تُدّعى أدق منها."""
    cell = float(payload.get("grid", {}).get("cellSizeDeg") or 0)
    metres = round(cell * METRES_PER_DEGREE, 1)
    return {
        layer["key"]: {
            "gridCellM": metres,
            "noteAr": "دقة شبكة الحزمة، لا دقة المصدر الأصلي.",
        }
        for layer in payload.get("layers", [])
    }


def _calibration_status(payload: dict[str, Any]) -> str:
    calibration = payload.get("calibration") or {}
    baseline = payload.get("wellBaseline") or {}
    if calibration.get("calibrated") is True:
        return "calibrated"
    if int(baseline.get("count") or 0) > 0:
        return "insufficient_wells"
    return "uncalibrated"


@dataclass(frozen=True)
class PackageRecord:
    region_id: str
    region_name_ar: str
    system: str
    package_version: str
    checksum: str
    bytes: int
    built_at: str
    calibration_status: str
    confidence_cap: str
    wells_used: int
    bbox: dict[str, float]
    storage_path: str
    is_current: bool


class PostgisRegistry:
    """سجل الحزم. الحزمة نفسها ملف؛ ما يُسجَّل هنا هو هويتها وحالتها."""

    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or settings.database_url
        if not self.database_url:
            raise RegistryUnavailable("سجل الحزم يحتاج DATABASE_URL")

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(self.database_url, connect_timeout=5, autocommit=True)

    def ensure_schema(self) -> dict[str, Any]:
        with self._connect() as conn:
            return pgschema.apply_schema(conn)

    # -- النشر -------------------------------------------------------------
    def register(self, package_path: str) -> dict[str, Any]:
        """يسجّل حزمة مبنية. يتحقق من التجزئة أولًا، ويرفض أي حزمة لا تطابقها."""
        with open(package_path, encoding="utf-8") as handle:
            package = json.load(handle)
        payload = package.get("payload")
        checksum = package.get("checksum")
        if not isinstance(payload, dict) or not isinstance(checksum, str):
            raise ValueError("الملف ليس حزمة نابعة: بلا payload أو بلا checksum.")
        actual = checksum_of(payload)
        if actual != checksum:
            raise ValueError(
                "تجزئة الحزمة لا تطابق محمولها: الملف عُدّل بعد بنائه أو تلف. لا يُسجَّل."
            )

        bbox = payload["bbox"]
        grid = payload.get("grid") or {}
        calibration_status = _calibration_status(payload)
        confidence_cap = "medium" if calibration_status == "calibrated" else "low"
        built_at = payload.get("builtAt")
        size = os.path.getsize(package_path)
        storage_path = os.path.abspath(package_path)

        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO basin (basin_id, name_ar, name_en, geom)
                VALUES (
                    %(basin_id)s, %(name_ar)s, %(name_en)s,
                    ST_Multi(ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, 4326))
                )
                ON CONFLICT (basin_id) DO UPDATE
                    SET name_ar = EXCLUDED.name_ar,
                        geom = EXCLUDED.geom
                """,
                {
                    "basin_id": payload["regionId"],
                    "name_ar": payload["regionNameAr"],
                    "name_en": payload["regionId"],
                    "west": bbox["west"],
                    "south": bbox["south"],
                    "east": bbox["east"],
                    "north": bbox["north"],
                },
            )
            cur.execute(
                "SELECT checksum FROM region_pack WHERE region_id = %s",
                (payload["regionId"],),
            )
            previous = cur.fetchone()
            cur.execute(
                """
                INSERT INTO region_pack (
                    region_id, basin_id, region_name_ar, system, package_version,
                    schema_version, checksum, bytes, built_at, resolution_m,
                    data_freshness, calibration_status, cv_metrics, confidence_cap,
                    wells_used, bbox, storage_path, is_current
                ) VALUES (
                    %(region_id)s, %(basin_id)s, %(name_ar)s, %(system)s, %(version)s,
                    %(schema_version)s, %(checksum)s, %(bytes)s, %(built_at)s,
                    %(resolution)s, %(freshness)s, %(calibration)s, NULL,
                    %(confidence)s, %(wells_used)s,
                    ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, 4326),
                    %(storage_path)s, true
                )
                ON CONFLICT (region_id) DO UPDATE SET
                    basin_id = EXCLUDED.basin_id,
                    region_name_ar = EXCLUDED.region_name_ar,
                    system = EXCLUDED.system,
                    package_version = EXCLUDED.package_version,
                    schema_version = EXCLUDED.schema_version,
                    checksum = EXCLUDED.checksum,
                    bytes = EXCLUDED.bytes,
                    built_at = EXCLUDED.built_at,
                    resolution_m = EXCLUDED.resolution_m,
                    data_freshness = EXCLUDED.data_freshness,
                    calibration_status = EXCLUDED.calibration_status,
                    confidence_cap = EXCLUDED.confidence_cap,
                    wells_used = EXCLUDED.wells_used,
                    bbox = EXCLUDED.bbox,
                    storage_path = EXCLUDED.storage_path,
                    is_current = true
                """,
                {
                    "region_id": payload["regionId"],
                    "basin_id": payload["regionId"],
                    "name_ar": payload["regionNameAr"],
                    "system": payload["system"],
                    "version": payload["packageVersion"],
                    "schema_version": payload.get("schemaVersion", 1),
                    "checksum": checksum,
                    "bytes": size,
                    "built_at": built_at,
                    "resolution": json.dumps(_resolution(payload), ensure_ascii=False),
                    "freshness": json.dumps(_layer_freshness(payload), ensure_ascii=False),
                    "calibration": calibration_status,
                    "confidence": confidence_cap,
                    "wells_used": int((payload.get("wellBaseline") or {}).get("count") or 0),
                    "west": bbox["west"],
                    "south": bbox["south"],
                    "east": bbox["east"],
                    "north": bbox["north"],
                    "storage_path": storage_path,
                },
            )
        return {
            "regionId": payload["regionId"],
            "checksum": checksum,
            "packageVersion": payload["packageVersion"],
            "bytes": size,
            "calibrationStatus": calibration_status,
            "confidenceCap": confidence_cap,
            "wellsUsed": int((payload.get("wellBaseline") or {}).get("count") or 0),
            "layers": [layer["key"] for layer in payload.get("layers", [])],
            "gridCellM": round(float(grid.get("cellSizeDeg") or 0) * METRES_PER_DEGREE, 1),
            "previousChecksum": previous["checksum"] if previous else None,
            "changed": (previous["checksum"] if previous else None) != checksum,
        }

    # -- القراءة -----------------------------------------------------------
    def list(self) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT region_id, region_name_ar, system, package_version, checksum,
                       bytes, built_at, calibration_status, confidence_cap, wells_used,
                       resolution_m, data_freshness, storage_path, is_current,
                       ST_XMin(bbox) AS west, ST_YMin(bbox) AS south,
                       ST_XMax(bbox) AS east, ST_YMax(bbox) AS north,
                       ST_Area(bbox::geography) / 1e6 AS area_km2
                FROM region_pack
                ORDER BY region_id
                """
            )
            return [self._row(row) for row in cur.fetchall()]

    def current(self, region_id: str) -> dict[str, Any] | None:
        for row in self.list():
            if row["regionId"] == region_id and row["isCurrent"]:
                return row
        return None

    @staticmethod
    def _row(row: dict[str, Any]) -> dict[str, Any]:
        built_at = row["built_at"]
        return {
            "regionId": row["region_id"],
            "regionNameAr": row["region_name_ar"],
            "system": row["system"],
            "packageVersion": row["package_version"],
            "checksum": row["checksum"],
            "bytes": int(row["bytes"]),
            "builtAt": built_at.isoformat() if isinstance(built_at, datetime) else built_at,
            "calibrationStatus": row["calibration_status"],
            "confidenceCap": row["confidence_cap"],
            "wellsUsed": int(row["wells_used"]),
            "resolutionM": row["resolution_m"],
            "dataFreshness": row["data_freshness"],
            "storagePath": row["storage_path"],
            "isCurrent": row["is_current"],
            "bbox": {
                "west": float(row["west"]),
                "south": float(row["south"]),
                "east": float(row["east"]),
                "north": float(row["north"]),
            },
            "areaKm2": round(float(row["area_km2"] or 0), 1),
        }
