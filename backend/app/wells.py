"""مساهمات الآبار: منطقة استقبال، وترقية بعد مراجعة. لا شيء هنا يُستخدم في حساب.

التخزين: Postgres عند وجود DATABASE_URL، وإلا ملف JSON محلي للتطوير والاختبار.
الحالتان تحفظان الشيء نفسه: مساهمة بحالة pending حتى يراجعها إنسان.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from .config import settings

# الحالات الأربع التي يطلبها المستخدم، مع "salty" القديمة و"unknown" للمجهول.
# success = منتجة، weak = ضعيفة، dry = جافة، dried_later = جفت لاحقًا.
OUTCOMES = ("success", "weak", "dry", "dried_later", "salty", "unknown")
# مصدر المعلومة: من قال هذا الرقم. ليس درجة إثبات؛ الإثبات حقل آخر.
INFORMATION_SOURCES = ("owner", "driller", "engineer", "field_visit", "document", "other", "unknown")
# كيف حُصل على الإحداثيات. قراءة من خريطة ليست قياسًا ميدانيًا، ولا تُسمّى كذلك.
COORDINATE_TYPES = ("measured_gps", "read_from_map", "reported_text", "unknown")
VERIFICATIONS = ("claim", "witnessed", "documented")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass
class Contribution:
    id: int
    lat: float
    lon: float
    basin_id: str | None = None
    claimed_outcome: str = "unknown"
    depth_m: float | None = None
    static_level_m: float | None = None
    water_level_date: str | None = None
    yield_lps: float | None = None
    rock_type: str | None = None
    information_source: str | None = None
    salinity_tds_ec: float | None = None
    salinity_note: str | None = None
    drilled_on: str | None = None
    host_lithology: str | None = None
    coordinate_type: str = "unknown"
    elevation_m: float | None = None
    source: str | None = None
    notes: str | None = None
    contributor_ref: str | None = None
    status: str = "pending"
    reviewer: str | None = None
    reviewed_at: str | None = None
    review_note: str | None = None
    promoted_well_id: int | None = None
    created_at: str = field(default_factory=_now)


class FileStore:
    """متجر ملف واحد، للتطوير والاختبار فقط. لا يدّعي أنه قاعدة بيانات."""

    def __init__(self, path: str) -> None:
        self.path = path
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"contributions": [], "wells": []}, handle)

    def _read(self) -> dict[str, Any]:
        with open(self.path, encoding="utf-8") as handle:
            return json.load(handle)

    def _write(self, data: dict[str, Any]) -> None:
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)

    def add(self, payload: dict[str, Any]) -> Contribution:
        data = self._read()
        next_id = max([row["id"] for row in data["contributions"]], default=0) + 1
        contribution = Contribution(
            id=next_id,
            lat=float(payload["lat"]),
            lon=float(payload["lon"]),
            basin_id=payload.get("basin_id"),
            claimed_outcome=payload.get("claimed_outcome", "unknown"),
            depth_m=payload.get("depth_m"),
            static_level_m=payload.get("static_level_m"),
            water_level_date=payload.get("water_level_date"),
            rock_type=payload.get("rock_type"),
            information_source=payload.get("information_source"),
            yield_lps=payload.get("yield_lps"),
            salinity_tds_ec=payload.get("salinity_tds_ec"),
            salinity_note=payload.get("salinity_note"),
            drilled_on=payload.get("drilled_on"),
            host_lithology=payload.get("host_lithology"),
            coordinate_type=payload.get("coordinate_type", "unknown"),
            elevation_m=payload.get("elevation_m"),
            source=payload.get("source"),
            notes=payload.get("notes"),
            contributor_ref=payload.get("contributor_ref"),
        )
        data["contributions"].append(asdict(contribution))
        self._write(data)
        return contribution

    def approved(self) -> list[dict[str, Any]]:
        return list(self._read()["wells"])

    def all(self) -> list[Contribution]:
        return [Contribution(**row) for row in self._read()["contributions"]]

    def get(self, contribution_id: int) -> Contribution | None:
        for row in self._read()["contributions"]:
            if row["id"] == contribution_id:
                return Contribution(**row)
        return None

    def verify(self, contribution_id: int, reviewer: str, outcome: str,
               verification: str, note: str | None) -> tuple[Contribution, int] | None:
        data = self._read()
        target = None
        for row in data["contributions"]:
            if row["id"] == contribution_id:
                target = row
                break
        if target is None:
            return None
        well_id = max([row["id"] for row in data["wells"]], default=0) + 1
        target.update(
            status="verified",
            reviewer=reviewer,
            reviewed_at=_now(),
            review_note=note,
            promoted_well_id=well_id,
        )
        data["wells"].append(
            {
                "id": well_id,
                "lat": target["lat"],
                "lon": target["lon"],
                "basin_id": target.get("basin_id"),
                "outcome": outcome,
                "verification": verification,
                "depth_m": target.get("depth_m"),
                "static_level_m": target.get("static_level_m"),
                "water_level_date": target.get("water_level_date"),
                "rock_type": target.get("rock_type"),
                "information_source": target.get("information_source"),
                "yield_lps": target.get("yield_lps"),
                "salinity_tds_ec": target.get("salinity_tds_ec"),
                "salinity_note": target.get("salinity_note"),
                "host_lithology": target.get("host_lithology") or target.get("rock_type"),
                "coordinate_type": target.get("coordinate_type"),
                "elevation_m": target.get("elevation_m"),
                "verified_by": reviewer,
                "verified_at": target["reviewed_at"],
                "source": "contribution",
            }
        )
        self._write(data)
        return Contribution(**target), well_id

    def amend(self, contribution_id: int, changes: dict[str, Any],
              reviewer: str, note: str | None) -> Contribution | None:
        """تعديل سجل ما زال في الانتظار: يُحفظ من عدّله ومتى، ولا يُعدَّل سجل مُراجَع."""
        data = self._read()
        target = None
        for row in data["contributions"]:
            if row["id"] == contribution_id:
                target = row
                break
        if target is None:
            return None
        if target["status"] != "pending":
            raise ValueError("لا يُعدَّل سجل بعد مراجعته؛ أنشئ سجلًا جديدًا بدلًا منه.")
        for key, value in changes.items():
            target[key] = value
        target["reviewer"] = reviewer
        target["reviewed_at"] = _now()
        if note:
            target["review_note"] = note
        self._write(data)
        return Contribution(**target)

    def counts(self) -> dict[str, int]:
        data = self._read()
        pending = sum(1 for row in data["contributions"] if row["status"] == "pending")
        return {"contributions": len(data["contributions"]), "pending": pending,
                "verified_wells": len(data["wells"])}


def store() -> FileStore:
    path = os.environ.get("NABAA_STAGING_FILE", os.path.join(settings.package_dir, "..", "staging.json"))
    return FileStore(os.path.abspath(path))
