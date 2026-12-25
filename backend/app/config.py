"""إعدادات الخدمة من متغيرات البيئة، بقيم افتراضية تعمل محليًا بلا قاعدة بيانات."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Settings:
    package_dir: str
    database_url: str | None
    max_package_bytes: int

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            package_dir=os.environ.get(
                "NABAA_PACKAGE_DIR",
                os.path.join(os.path.dirname(__file__), "..", "..", "data", "packages"),
            ),
            database_url=os.environ.get("DATABASE_URL") or None,
            max_package_bytes=int(os.environ.get("NABAA_MAX_PACKAGE_BYTES", str(64 * 1024 * 1024))),
        )


settings = Settings.from_env()
