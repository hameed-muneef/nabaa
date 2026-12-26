"""نشر حزمة مبنية: تسجيلها في PostGIS.

منطق التسجيل مكتوب مرة واحدة في `backend/app/registry.py`، وهذا الملف يستدعيه
بدل أن ينسخه. السبب: نسختان من نفس القاعدة تفترقان دائمًا، وأول ما يفترق هو
حساب التجزئة.

الترتيب المقصود: `build` ينتج الملف، `publish` يسجّله. الملف يبقى المصدر الذي
يخدمه الـAPI، والسجل يقول أي نسخة هي الحالية وبتجزئتها.
"""

from __future__ import annotations

import os
import sys
from typing import Any

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(REPO_ROOT, "backend")
if BACKEND_DIR not in sys.path:  # كي يوجد app.registry بلا تثبيت حزمة
    sys.path.insert(0, BACKEND_DIR)

from app.registry import PostgisRegistry, RegistryUnavailable  # noqa: E402

__all__ = ["publish", "PostgisRegistry", "RegistryUnavailable"]


def publish(
    package_path: str,
    database_url: str | None = None,
    apply_schema: bool = True,
) -> dict[str, Any]:
    """يسجّل حزمة في PostGIS بعد التحقق من تجزئتها.

    apply_schema: يطبّق schema.sql والترحيلات إن لم تكن مطبّقة، قبل الإدراج لا بعده.
    آمن على قاعدة فيها المخطط، ولا يفعل شيئًا إن كان كل شيء مطبّقًا.
    """
    registry = PostgisRegistry(database_url or os.environ.get("DATABASE_URL"))
    schema = registry.ensure_schema() if apply_schema else None
    result = registry.register(package_path)
    result["schema"] = schema
    return result
