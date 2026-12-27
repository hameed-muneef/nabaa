"""كل حزمة تُشحن فعلًا في public/packages يجب أن تجتاز نفس حارس البناء.

سبب وجود هذا الملف: الحارس في package.py كان مُختبَرًا على حزم مُصنَّعة داخل
الاختبارات فقط، ولا اختبار في pipeline/tests كان يقرأ الحزمة التي تُشحن. فمرّت
حزمة عمران بحافة جنوبية تدّعي 125 مترًا لا تحملها، ومرّت الاختبارات خضراء،
ولم يلاحظها إلا من قاس الأرقام بيده.

القاعدة: الحزمة التي لا تجتاز التحقق ليست قابلة للشحن، والاختبار يفشل عند أول
حزمة مخالفة ويسمّي الملف والسبب.
"""

from __future__ import annotations

import glob
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nabaa_pipeline.package import validate_package  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SHIPPED = sorted(glob.glob(os.path.join(ROOT, "public", "packages", "*.nabaa.json")))


def test_at_least_one_package_is_shipped():
    """قائمة فارغة تعني أن الاختبار يمرّ بلا أن يفحص شيئًا. هذا لا يُقبل."""
    assert SHIPPED, "لا حزمة في public/packages: الحارس لم يفحص شيئًا."


@pytest.mark.parametrize("path", SHIPPED, ids=[os.path.basename(item) for item in SHIPPED])
def test_shipped_package_passes_validation(path: str) -> None:
    with open(path, encoding="utf-8") as handle:
        package = json.load(handle)
    errors = validate_package(package)
    assert errors == [], f"{os.path.basename(path)} غير صالحة للشحن:\n- " + "\n- ".join(errors)


@pytest.mark.parametrize("path", SHIPPED, ids=[os.path.basename(item) for item in SHIPPED])
def test_shipped_package_edges_come_from_its_grid(path: str) -> None:
    """الفحص الصريح للحدود، مستقلًا عن بقية القواعد: الشبكة وحدها هي المصدر."""
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)["payload"]
    grid, bbox = payload["grid"], payload["bbox"]
    cell = grid["cellSizeDeg"]
    assert abs(grid["width"] * cell - (bbox["east"] - bbox["west"])) <= 1e-6
    assert abs(grid["height"] * cell - (bbox["north"] - bbox["south"])) <= 1e-6


# ---------------------------------------------------------------------------
# المانيفست وصف للحزمة، لا نسخة ثانية منها.
# ---------------------------------------------------------------------------
from nabaa_pipeline.manifest import manifest_path_for, mismatches  # noqa: E402

DATA_PACKAGES = sorted(glob.glob(os.path.join(ROOT, "data", "packages", "*.nabaa.json")))


@pytest.mark.parametrize(
    "path", DATA_PACKAGES, ids=[os.path.basename(item) for item in DATA_PACKAGES]
)
def test_manifest_agrees_with_its_package(path: str) -> None:
    """ما يُشحن في data/packages: المانيفست والحزمة يجب أن يقولا الشيء نفسه.

    الشبكة والبُعد والتجزئة وحدود الحزمة الأربعة، لأنها ما يقرأه العميل من
    /api/v1/packs/latest. مانيفست يخالفها يعني عميلًا يُخدع بحزمة سليمة.
    """
    manifest_path = manifest_path_for(path)
    if not os.path.exists(manifest_path):
        pytest.skip(f"لا مانيفست لـ{os.path.basename(path)}")
    problems = mismatches(path, manifest_path)
    assert problems == [], (
        f"{os.path.basename(manifest_path)} لا يطابق {os.path.basename(path)}:\n- "
        + "\n- ".join(problems)
    )
