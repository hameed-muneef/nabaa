"""سجل الحزم في PostGIS: نسخ مؤرَّخة موقَّعة، ومؤشر واحد للحالية لكل منطقة.

قبل هذا الملف كان خط الإنتاج يكتب ملفًا على القرص وينتهي دوره، والـAPI يقرأ
index.json. فلم يكن في قاعدة البيانات أي أثر لما نُشر.

ثم صار الصف الواحد يُستبدل، وهذا خطأ في التصور: الحزمة المنشورة منتج مؤرَّخ،
ومن حمّل نسخة أمس يبقى محتاجًا إليها. الآن كل (منطقة، إصدار) صف، وكل (منطقة،
تجزئة) صف واحد، والحالية تُعلَّم بـis_current مع فهرس جزئي يضمن أنها واحدة.

والتوقيع: كل صف يحمل توقيع Ed25519 على تجزئة الحمولة، ومعرّف المفتاح، والمفتاح
العام. التحقق لا يحتاج المفتاح الخاص، ومن يخدم الملف يتحقق منه قبل أن يرسله.

قاعدة التجزئة نفسها في ثلاثة أماكن، وهي واحدة: `serialize` هنا،
و`pipeline/nabaa_pipeline/package.py`، و`src/data/sha256.ts`. اختبار
`backend/tests/test_postgis.py::test_checksum_matches_pipeline` يثبت أنها تتفق.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

from . import pgschema
from .config import settings
from . import signing

# نفس التطبيع: JavaScript يكتب 1 وبايثون يكتب 1.0، والتجزئة على النص نفسه.
_TRAILING_ZERO = re.compile(r"(?<=[0-9])\.0(?=[,\]}:])")

METRES_PER_DEGREE = 111_320.0


class RegistryUnavailable(RuntimeError):
    """لا DATABASE_URL: السجل غير مهيّأ. ليست جريمة، لكن يجب أن تُقال."""


class PackageNotFoundInRegistry(LookupError):
    """لا نسخة بهذا المحدِّد لهذه المنطقة."""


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
    id: int
    region_id: str
    region_name_ar: str
    system: str
    package_version: str
    checksum: str
    signature: str | None
    signer_key_id: str | None
    bytes: int
    built_at: str
    calibration_status: str
    confidence_cap: str
    wells_used: int
    bbox: dict[str, float]
    storage_path: str
    is_current: bool


class PostgisRegistry:
    """سجل الحزم. الحزمة نفسها ملف؛ ما يُسجَّل هنا هو هويتها وتوقيعها وحالتها."""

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
    def _archive(self, package_path: str, region_id: str, version: str) -> str:
        """نسخة مؤرشفة لكل إصدار، لأن مسار البناء يُكتب فوق نفسه كل مرة."""
        history_dir = os.path.join(settings.package_dir, "history", region_id)
        os.makedirs(history_dir, exist_ok=True)
        target = os.path.join(history_dir, f"{version}.nabaa.json")
        if os.path.abspath(target) != os.path.abspath(package_path):
            shutil.copyfile(package_path, target)
        return target

    def register(self, package_path: str, signer: signing.Signer | None = None) -> dict[str, Any]:
        """يسجّل نسخة موقَّعة. يتحقق من التجزئة، ويوقّع، ويزيح مؤشر الحالية."""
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

        signer = signer or signing.signer_from_env()
        signature = signer.sign(checksum)
        public_key = signing.public_key_b64(signer)
        # تحقق ذاتي قبل الكتابة: مفتاح تالف أو ترميز خاطئ يُكتشف الآن لا عند أول تنزيل.
        if not signing.verify(public_key, checksum, signature):
            raise ValueError("التوقيع لا يتحقق بالمفتاح العام نفسه: مفتاح التوقيع غير صالح.")
        trusted = os.environ.get("NABAA_TRUSTED_KEY_ID")
        if trusted and signer.key_id != trusted:
            raise ValueError(
                f"مفتاح التوقيع {signer.key_id} ليس المفتاح الموثوق {trusted}."
            )

        bbox = payload["bbox"]
        grid = payload.get("grid") or {}
        calibration_status = _calibration_status(payload)
        confidence_cap = "medium" if calibration_status == "calibrated" else "low"
        size = os.path.getsize(package_path)
        storage_path = self._archive(package_path, payload["regionId"], payload["packageVersion"])
        # البايتات تُحفظ في الصف أيضًا: العامل والخدمة قد لا يتشاركان قرصًا.
        with open(package_path, "rb") as handle:
            blob = handle.read()

        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO basin (basin_id, name_ar, name_en, geom)
                VALUES (
                    %(basin_id)s, %(name_ar)s, %(name_en)s,
                    ST_Multi(ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, 4326))
                )
                ON CONFLICT (basin_id) DO UPDATE
                    SET name_ar = EXCLUDED.name_ar, geom = EXCLUDED.geom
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
            with conn.transaction():
                cur.execute(
                    "SELECT id, checksum, is_current FROM region_package "
                    "WHERE region_id = %s AND checksum = %s",
                    (payload["regionId"], checksum),
                )
                existing = cur.fetchone()
                # مؤشر الحالية ينتقل في نفس المعاملة: لا لحظة بلا نسخة حالية ولا لحظتان.
                cur.execute(
                    """
                    UPDATE region_package
                    SET is_current = false, superseded_at = now()
                    WHERE region_id = %s AND is_current AND checksum <> %s
                    """,
                    (payload["regionId"], checksum),
                )
                cur.execute(
                    """
                    INSERT INTO region_package (
                        region_id, basin_id, region_name_ar, system, package_version,
                        schema_version, checksum, signature, signer_key_id, signer_public_key,
                        bytes, built_at, resolution_m, data_freshness, calibration_status,
                        cv_metrics, confidence_cap, wells_used, bbox, storage_path, content,
                        is_current
                    ) VALUES (
                        %(region_id)s, %(basin_id)s, %(name_ar)s, %(system)s, %(version)s,
                        %(schema_version)s, %(checksum)s, %(signature)s, %(key_id)s, %(public_key)s,
                        %(bytes)s, %(built_at)s, %(resolution)s, %(freshness)s, %(calibration)s,
                        NULL, %(confidence)s, %(wells_used)s,
                        ST_MakeEnvelope(%(west)s, %(south)s, %(east)s, %(north)s, 4326),
                        %(storage_path)s, %(content)s, true
                    )
                    ON CONFLICT (region_id, checksum) DO UPDATE SET
                        region_name_ar = EXCLUDED.region_name_ar,
                        package_version = EXCLUDED.package_version,
                        signature = EXCLUDED.signature,
                        signer_key_id = EXCLUDED.signer_key_id,
                        signer_public_key = EXCLUDED.signer_public_key,
                        bytes = EXCLUDED.bytes,
                        built_at = EXCLUDED.built_at,
                        resolution_m = EXCLUDED.resolution_m,
                        data_freshness = EXCLUDED.data_freshness,
                        calibration_status = EXCLUDED.calibration_status,
                        confidence_cap = EXCLUDED.confidence_cap,
                        wells_used = EXCLUDED.wells_used,
                        bbox = EXCLUDED.bbox,
                        storage_path = EXCLUDED.storage_path,
                        content = EXCLUDED.content,
                        is_current = true,
                        superseded_at = NULL
                    RETURNING id
                    """,
                    {
                        "region_id": payload["regionId"],
                        "basin_id": payload["regionId"],
                        "name_ar": payload["regionNameAr"],
                        "system": payload["system"],
                        "version": payload["packageVersion"],
                        "schema_version": payload.get("schemaVersion", 1),
                        "checksum": checksum,
                        "signature": signature,
                        "key_id": signer.key_id,
                        "public_key": public_key,
                        "bytes": size,
                        "built_at": payload.get("builtAt"),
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
                        "content": blob,
                    },
                )
                row_id = cur.fetchone()["id"]
        return {
            "id": row_id,
            "regionId": payload["regionId"],
            "checksum": checksum,
            "packageVersion": payload["packageVersion"],
            "signature": signature,
            "signerKeyId": signer.key_id,
            "bytes": size,
            "calibrationStatus": calibration_status,
            "confidenceCap": confidence_cap,
            "wellsUsed": int((payload.get("wellBaseline") or {}).get("count") or 0),
            "layers": [layer["key"] for layer in payload.get("layers", [])],
            "gridCellM": round(float(grid.get("cellSizeDeg") or 0) * METRES_PER_DEGREE, 1),
            "storagePath": storage_path,
            "previousChecksum": existing["checksum"] if existing else None,
            "changed": existing is None,
        }

    # -- القراءة -----------------------------------------------------------
    def versions(self, region_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, region_id, region_name_ar, system, package_version, checksum,
                       signature, signer_key_id, signer_public_key, bytes, built_at, registered_at,
                       superseded_at, calibration_status, confidence_cap, wells_used,
                       resolution_m, data_freshness, storage_path, is_current,
                       ST_XMin(bbox) AS west, ST_YMin(bbox) AS south,
                       ST_XMax(bbox) AS east, ST_YMax(bbox) AS north,
                       ST_Area(bbox::geography) / 1e6 AS area_km2
                FROM region_package
                WHERE region_id = %s
                ORDER BY built_at DESC, id DESC
                """,
                (region_id,),
            )
            return [self._row(row) for row in cur.fetchall()]

    def list(self) -> list[dict[str, Any]]:
        """كل النسخ، الأحدث أولًا. الحالية تُعلَّم بـisCurrent."""
        with self._connect() as conn, conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, region_id, region_name_ar, system, package_version, checksum,
                       signature, signer_key_id, signer_public_key, bytes, built_at, registered_at,
                       superseded_at, calibration_status, confidence_cap, wells_used,
                       resolution_m, data_freshness, storage_path, is_current,
                       ST_XMin(bbox) AS west, ST_YMin(bbox) AS south,
                       ST_XMax(bbox) AS east, ST_YMax(bbox) AS north,
                       ST_Area(bbox::geography) / 1e6 AS area_km2
                FROM region_package
                ORDER BY region_id, built_at DESC, id DESC
                """
            )
            return [self._row(row) for row in cur.fetchall()]

    def current(self, region_id: str) -> dict[str, Any] | None:
        for row in self.versions(region_id):
            if row["isCurrent"]:
                return row
        return None

    def resolve(self, region_id: str, selector: str) -> dict[str, Any]:
        """نسخة بمحدِّد: معرّف الصف، أو الإصدار، أو تاريخ البناء YYYY-MM-DD."""
        rows = self.versions(region_id)
        if not rows:
            raise PackageNotFoundInRegistry(f"لا نسخة مسجّلة للمنطقة {region_id}")
        if selector in ("current", "latest"):
            for row in rows:
                if row["isCurrent"]:
                    return row
            return rows[0]
        for row in rows:
            if str(row["id"]) == selector or row["packageVersion"] == selector:
                return row
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", selector):
            same_day = [row for row in rows if (row["builtAt"] or "").startswith(selector)]
            if same_day:
                return same_day[0]
        raise PackageNotFoundInRegistry(f"لا نسخة «{selector}» للمنطقة {region_id}")

    def verify_record(self, record: dict[str, Any]) -> dict[str, Any]:
        """يتحقق أن الملف على القرص ما زال يطابق ما سُجِّل ووُقّع.

        ثلاث فحوص: الملف موجود، وتجزئته هي المسجَّلة، وتوقيعه يتحقق بالمفتاح
        المسجَّل. أي فشل يعني أن ما سيُرسل ليس ما نُشر.
        """
        raw = self.package_bytes(record)
        if raw is None:
            return {"ok": False, "reason": "missing-file", "path": record["storagePath"]}
        try:
            package = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {"ok": False, "reason": "unreadable-file", "path": record["storagePath"]}
        payload = package.get("payload") or {}
        checksum = checksum_of(payload)
        if checksum != record["checksum"]:
            return {"ok": False, "reason": "checksum-mismatch",
                    "expected": record["checksum"], "actual": checksum}
        public_key = self._public_key(record)
        if not public_key or not record.get("signature"):
            return {"ok": False, "reason": "unsigned"}
        if not signing.verify(public_key, record["checksum"], record["signature"]):
            return {"ok": False, "reason": "signature-mismatch",
                    "signerKeyId": record.get("signerKeyId")}
        return {"ok": True, "checksum": checksum, "signerKeyId": record.get("signerKeyId")}

    def package_bytes(self, record: dict[str, Any]) -> bytes | None:
        """بايتات الحزمة: من الملف إن وُجد، وإلا من صفها في القاعدة.

        على مستضيف بلا قرص مشترك بين العامل والخدمة، الملف قد لا يوجد عند من
        يخدم الطلب. الصف هو المصدر الذي لا يضيع.
        """
        path = record.get("storagePath")
        if path and os.path.exists(path):
            with open(path, "rb") as handle:
                return handle.read()
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT content FROM region_package WHERE id = %s", (record["id"],))
            row = cur.fetchone()
        return bytes(row[0]) if row and row[0] is not None else None

    def _public_key(self, record: dict[str, Any]) -> str | None:
        if record.get("signerPublicKey"):
            return record["signerPublicKey"]
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT signer_public_key FROM region_package WHERE id = %s", (record["id"],)
            )
            row = cur.fetchone()
        return row[0] if row else None

    @staticmethod
    def _row(row: dict[str, Any]) -> dict[str, Any]:
        def iso(value: Any) -> Any:
            return value.isoformat() if isinstance(value, datetime) else value

        return {
            "id": int(row["id"]),
            "regionId": row["region_id"],
            "regionNameAr": row["region_name_ar"],
            "system": row["system"],
            "packageVersion": row["package_version"],
            "checksum": row["checksum"],
            "signature": row["signature"],
            "signerKeyId": row["signer_key_id"],
            "signerPublicKey": row.get("signer_public_key"),
            "bytes": int(row["bytes"]),
            "builtAt": iso(row["built_at"]),
            "registeredAt": iso(row["registered_at"]),
            "supersededAt": iso(row["superseded_at"]),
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
