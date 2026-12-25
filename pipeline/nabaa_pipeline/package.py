"""بناء ملف حزمة المنطقة بنفس صيغة التطبيق، مع تجزئة SHA-256 على الحمولة."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

PERMIT_NOTICE = {
    "textAr": (
        "الحفر حتى 60 م لا يحتاج ترخيصًا، مع تعميق مرة واحدة 20 م، أي نحو 80 م عمليًا. "
        "ما فوق ذلك يحتاج إذنًا مسبقًا من فرع الهيئة العامة للموارد المائية في محافظتك. "
        "الرسوم والمدة غير معروفة لنا، فاسأل الفرع."
    ),
    "maxUnlicensedDepthM": 60,
    "oneTimeDeepeningM": 20,
}

# ترتيب المفاتيح هنا هو ترتيبها في الملف، وهو نفسه ما تُحسب عليه التجزئة في التطبيق.
PAYLOAD_KEYS = (
    "schemaVersion",
    "packageVersion",
    "regionId",
    "regionNameAr",
    "system",
    "bbox",
    "coverage",
    "grid",
    "layers",
    "weights",
    "wellBaseline",
    "wellsReference",
    "calibration",
    "calibrationContext",
    "samplingHistory",
    "validation",
    "subsidence",
    "permitNotice",
    "sample",
    "builtAt",
)


# JavaScript يكتب 1 لا 1.0، وبايثون يكتب 1.0. التطبيع يجعل السلسلتين متطابقتين،
# لأن التجزئة تُحسب على النص نفسه في الطرفين.
_TRAILING_ZERO = re.compile(r"(?<=[0-9])\.0(?=[,\]}:])")


def serialize(payload: dict[str, Any]) -> str:
    """تسلسل واحد يستخدمه الملف والتجزئة، ويطابق JSON.stringify في التطبيق."""
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return _TRAILING_ZERO.sub("", body)


def checksum_of(payload: dict[str, Any]) -> str:
    """نفس حساب التطبيق: SHA-256 على JSON مضغوط بلا مسافات، وبنفس ترتيب المفاتيح."""
    return hashlib.sha256(serialize(payload).encode("utf-8")).hexdigest()


# حقول اختيارية: غيابها لا يفسد الحزمة، وحضورها يأخذ موضعه في الترتيب نفسه.
OPTIONAL_KEYS = ("coverage", "wellsReference", "calibrationContext", "samplingHistory", "validation")


def build_package(payload: dict[str, Any]) -> dict[str, Any]:
    missing = [key for key in PAYLOAD_KEYS if key not in payload and key not in OPTIONAL_KEYS]
    if missing:
        raise ValueError(f"الحمولة ناقصة حقولًا: {', '.join(missing)}")
    ordered = {key: payload[key] for key in PAYLOAD_KEYS if key in payload}
    return {"payload": ordered, "checksum": checksum_of(ordered)}


def write_package(package: dict[str, Any], path: str) -> str:
    body = '{"payload":' + serialize(package["payload"]) + ',"checksum":"' + package["checksum"] + '"}'

    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    return package["checksum"]


def validate_package(package: dict[str, Any]) -> list[str]:
    """نفس قواعد المحمّل في التطبيق، مكتوبة هنا كي يرفض الخط حزمته قبل شحنها."""
    errors: list[str] = []
    payload = package.get("payload")
    checksum = package.get("checksum")
    if not isinstance(payload, dict):
        return ["الحزمة بلا حمولة."]
    if not isinstance(checksum, str) or len(checksum) != 64:
        errors.append("الحزمة بلا تجزئة صالحة.")
    if payload.get("schemaVersion") != 1:
        errors.append("إصدار صيغة الحزمة غير مدعوم.")
    for key in ("packageVersion", "regionId", "regionNameAr"):
        if not isinstance(payload.get(key), str) or not payload.get(key):
            errors.append(f"الحزمة بلا {key}.")
    if payload.get("system") not in (
        "volcanic-highlands",
        "tihama",
        "eastern-plateau",
        "closed-basins",
    ):
        errors.append("النظام الهيدروجيولوجي غير معروف.")
    bbox = payload.get("bbox") or {}
    if not all(isinstance(bbox.get(k), (int, float)) for k in ("west", "south", "east", "north")):
        errors.append("حدود الحزمة غير صالحة.")
    grid = payload.get("grid") or {}
    width = grid.get("width") or 0
    height = grid.get("height") or 0
    cell = grid.get("cellSizeDeg") or 0
    if width <= 0 or height <= 0 or cell <= 0:
        errors.append("شبكة الحزمة غير صالحة.")
    layers = payload.get("layers") or []
    if not layers:
        errors.append("الحزمة بلا طبقات.")
    for layer in layers:
        if len(layer.get("values") or []) != width * height:
            errors.append(f"الطبقة «{layer.get('key')}» بعدد خلايا مخالف للشبكة.")
        for key in ("labelAr", "source", "sourceDate"):
            if not layer.get(key):
                errors.append(f"الطبقة «{layer.get('key')}» بلا {key}.")
        if layer.get("kind") not in ("potential", "factor", "mask"):
            errors.append(f"الطبقة «{layer.get('key')}» بنوع غير معروف.")
    kinds = {layer.get("kind") for layer in layers}
    if "potential" not in kinds:
        errors.append("الحزمة بلا طبقة أولوية.")
    if "mask" not in kinds:
        errors.append("الحزمة بلا طبقة حجب.")
    baseline = payload.get("wellBaseline") or {}
    if not isinstance(baseline.get("count"), int) or baseline.get("count") < 0:
        errors.append("سجل الآبار غير صالح.")
    coverage = payload.get("coverage")
    if coverage is not None:
        bbox = payload.get("bbox") or {}
        if not all(isinstance(coverage.get(side), (int, float)) for side in ("west", "south", "east", "north")):
            errors.append("نطاق العمل المعلن (coverage) غير صالح.")
        elif coverage["west"] < bbox.get("west", 0) - 1e-9 or coverage["east"] > bbox.get("east", 0) + 1e-9 or \
                coverage["south"] < bbox.get("south", 0) - 1e-9 or coverage["north"] > bbox.get("north", 0) + 1e-9:
            errors.append("نطاق العمل المعلن أوسع من حدود الحزمة، ولا يمكن أن يعد ببيانات لا تحملها.")

    context = payload.get("calibrationContext")
    if context is not None:
        if context.get("notWellRecords") is not True:
            errors.append("سياق المعايرة يجب أن يُعلن أنه ليس سجلات آبار مقدَّمة.")
        records = context.get("recordsData") or []
        if not isinstance(context.get("records"), int) or context.get("records") != len(records):
            errors.append("سياق المعايرة بعدد سجلات مخالف لعدده المعلن.")
        for record in records:
            if record.get("lat") is not None or record.get("lon") is not None:
                if not isinstance(record.get("lat"), (int, float)) or not isinstance(record.get("lon"), (int, float)):
                    errors.append("سياق المعايرة فيه إحداثي غير صالح.")
                    break

    reference = payload.get("wellsReference")
    if reference is not None:
        points = reference.get("points") or []
        if not isinstance(reference.get("count"), int) or reference.get("count") != len(points):
            errors.append("طبقة الآبار المرجعية بعدد نقاط مخالف لعددها المعلن.")
        if reference.get("notCalibration") is not True:
            errors.append("طبقة الآبار المرجعية يجب أن تُعلن صراحة أنها ليست معايرة.")
        for point in points:
            if not isinstance(point.get("lat"), (int, float)) or not isinstance(point.get("lon"), (int, float)):
                errors.append("طبقة الآبار المرجعية فيها نقطة بلا إحداثيات صالحة.")
                break
    if not isinstance((payload.get("calibration") or {}).get("calibrated"), bool):
        errors.append("حالة المعايرة غير صالحة.")
    if checksum and checksum_of(payload) != checksum:
        errors.append("التجزئة لا تطابق الحمولة.")
    return errors
