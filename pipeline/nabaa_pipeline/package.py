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


# تفاوت مسموح بين الشبكة وحدودها، بالدرجات. أضيق من أي خلية بأربع مرات تقريبًا،
# وواسع بما يكفي لخطأ التمثيل العائم في ضرب بسيط.
GRID_TOLERANCE_DEG = 1e-6


def grid_bbox(west: float, south: float, cell_size_deg: float,
              width: int, height: int) -> dict[str, float]:
    """حدود الشبكة كما كُتبت فعلًا، لا كما طُلبت.

    الحزمة التي تُقصّ إلى خلايا كاملة يجب أن تُعلن الحدود الباقية بعد القص. إعلان
    الحد المطلوب يعني ادّعاء أرض لا تحملها الحزمة: 125 مترًا في حزمة عمران.
    """
    # التقريب إلى 9 منازل (نحو 0.1 مم): يمنع ضجيج الفاصلة العائمة من الدخول في
    # الحدود ومنها في التجزئة، فتشغيلان بنفس المدخلات يعطيان نفس البايتات.
    return {
        "west": round(west, 9),
        "south": round(south, 9),
        "east": round(west + width * cell_size_deg, 9),
        "north": round(south + height * cell_size_deg, 9),
    }


def grid_consistency_errors(payload: dict[str, Any]) -> list[str]:
    """الشبكة وحدودها ونطاق العمل: هل تتفق في الخلايا، لا في النية.

    خطأ هنا يعني حزمة تدّعي أرضًا لا تحملها، أو تحمل صفًا لا تعلنه. لا يُصحَّح
    بتحذير: الحزمة تُرفض، لأن ما يقرأها يثق بحدودها.
    """
    errors: list[str] = []
    grid = payload.get("grid") or {}
    bbox = payload.get("bbox") or {}
    width = grid.get("width") or 0
    height = grid.get("height") or 0
    cell = grid.get("cellSizeDeg") or 0
    if width <= 0 or height <= 0 or cell <= 0:
        return ["شبكة الحزمة غير صالحة."]

    def cells(span: float) -> float:
        return span / cell

    dx = (bbox.get("east", 0) - bbox.get("west", 0))
    dy = (bbox.get("north", 0) - bbox.get("south", 0))
    if abs(width * cell - dx) > GRID_TOLERANCE_DEG:
        errors.append(
            f"عرض الشبكة لا يطابق حدودها: {width} خلية × {cell} = {width * cell:.9f}°، "
            f"والحدود تعلن {dx:.9f}° (فرق {abs(width * cell - dx) * 111320:.0f} م). "
            "أما تُقصّ الحدود إلى الخلايا الباقية، أو تُضاف الأعمدة الناقصة."
        )
    if abs(height * cell - dy) > GRID_TOLERANCE_DEG:
        errors.append(
            f"ارتفاع الشبكة لا يطابق حدودها: {height} صفًا × {cell} = {height * cell:.9f}°، "
            f"والحدود تعلن {dy:.9f}° (فرق {abs(height * cell - dy) * 111320:.0f} م، "
            f"{cells(dy):.3f} خلية). أما يُقصّ الحد إلى الصفوف الباقية، أو يُضاف الصف الناقص."
        )

    # حواف معلنة داخل الشبكة نفسها (grid.cellEdges) كانت تحمل الرقم القديم بعد
    # تصحيح bbox: رقم ثانٍ لنفس الحافة، يُقرأ بدل الأول. يُفحص هنا أيضًا.
    edges = grid.get("cellEdges")
    if isinstance(edges, dict):
        for side in ("west", "south", "east", "north"):
            value = edges.get(side)
            if value is None:
                continue
            if abs(float(value) - float(bbox.get(side, 0))) > GRID_TOLERANCE_DEG:
                errors.append(
                    f"grid.cellEdges.{side} يخالف حدود الحزمة: {value} مقابل {bbox.get(side)}. "
                    "حافتان لنفس الحد في حزمة واحدة."
                )

    coverage = payload.get("coverage")
    if coverage is not None:
        for axis, count in (("العرض", width), ("الارتفاع", height)):
            span = (coverage.get("east", 0) - coverage.get("west", 0)) if axis == "العرض" \
                else (coverage.get("north", 0) - coverage.get("south", 0))
            if abs(count * cell - span) > GRID_TOLERANCE_DEG:
                errors.append(
                    f"نطاق العمل لا يطابق الشبكة في {axis}: {count} خلية × {cell} = "
                    f"{count * cell:.9f}°، والنطاق يعلن {span:.9f}°."
                )
    return errors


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
    errors.extend(grid_consistency_errors(payload))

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
