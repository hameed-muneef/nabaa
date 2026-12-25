"""قراءة الحزم من القرص. لا تحتاج قاعدة بيانات، فتعمل الاختبارات بلا PostGIS."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from typing import Any


class PackageNotFound(Exception):
    pass


@dataclass(frozen=True)
class PackageEntry:
    region_id: str
    region_name_ar: str
    file: str
    bytes: int
    checksum: str
    raw: dict[str, Any]


class PackageRepository:
    """فهرس data/packages/index.json هو المصدر الوحيد لما هو متاح."""

    def __init__(self, package_dir: str, max_package_bytes: int = 64 * 1024 * 1024) -> None:
        self.package_dir = os.path.abspath(package_dir)
        self.max_package_bytes = max_package_bytes

    def _index(self) -> dict[str, Any]:
        path = os.path.join(self.package_dir, "index.json")
        if not os.path.exists(path):
            return {"schemaVersion": 1, "packages": []}
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def list(self) -> list[dict[str, Any]]:
        return list(self._index().get("packages", []))

    def get(self, region_id: str) -> PackageEntry:
        for entry in self.list():
            if entry.get("regionId") == region_id:
                path = os.path.join(self.package_dir, entry["file"])
                if not os.path.exists(path):
                    raise PackageNotFound(region_id)
                return PackageEntry(
                    region_id=region_id,
                    region_name_ar=entry.get("regionNameAr", region_id),
                    file=path,
                    bytes=os.path.getsize(path),
                    checksum=entry.get("checksum", ""),
                    raw=entry,
                )
        raise PackageNotFound(region_id)

    def read(self, region_id: str) -> tuple[bytes, str]:
        entry = self.get(region_id)
        size = os.path.getsize(entry.file)
        if size > self.max_package_bytes:
            raise ValueError(f"حزمة أكبر من الحد المسموح: {size} بايت")
        with open(entry.file, "rb") as handle:
            body = handle.read()
        return body, hashlib.sha256(body).hexdigest()
