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
    "rockClasses",
    "score",
    "weights",
    "wellBaseline",
    "wells",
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
OPTIONAL_KEYS = ("coverage", "wells", "score", "rockClasses", "wellsReference", "calibrationContext", "samplingHistory", "validation")

# أنواع سطح الدرجة. ما ليس refit كاملًا يجب أن يقول ذلك في الحزمة نفسها.
SCORE_KINDS = ("six-factor-refit", "fewer-inputs", "terrain-derived")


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


def wells_errors(payload: dict[str, Any]) -> list[str]:
    """كتلة الآبار ذات النتيجة: كل رقم فيها يجب أن يطابق نقاطها.

    الفشل هنا مقصود: كتلة تقول 5180 وتحمل 5179 نقطة ستُطبع كنسبة، والنسبة التي لا
    يعرف قارئها من أين جاءت أسوأ من غيابها.
    """
    from .wells import ALL_STATUSES, DEPTH_BINS, POINT_FIELDS, WELL_TYPES

    errors: list[str] = []
    wells = payload.get("wells")
    if wells is None:
        return errors
    bbox = payload.get("bbox") or {}
    points = wells.get("points") or []
    count = wells.get("count")
    if not isinstance(count, int) or count != len(points):
        errors.append("كتلة الآبار بعدد نقاط مخالف لعددها المعلن.")
    resolved_statuses = wells.get("resolvedStatuses") or []
    if not isinstance(resolved_statuses, list) or not resolved_statuses:
        errors.append("كتلة الآبار بلا تعريف لما يُعدّ محلولًا (resolvedStatuses).")
        resolved_statuses = []
    for status in resolved_statuses:
        if status not in ALL_STATUSES:
            errors.append(f"كتلة الآبار تعلن حالة غير معروفة: {status!r}.")
    for key in ("source", "sourceDate", "gaps"):
        if not isinstance(wells.get(key), str) or not wells.get(key).strip():
            errors.append(f"كتلة الآبار بلا {key}.")

    fields = wells.get("pointFields") or []
    if list(fields) != list(POINT_FIELDS):
        errors.append(
            f"كتلة الآبار بترتيب حقول غير معروف: {fields}. المتوقع {list(POINT_FIELDS)}."
        )
        return errors
    tables = wells.get("codeTables") or {}
    types_table = tables.get("wellTypes") or []
    statuses_table = tables.get("statuses") or []
    depth_table = tables.get("depthClasses") or []
    sources_table = tables.get("statusSources") or []
    if list(types_table) != list(WELL_TYPES):
        errors.append("جدول رموز أنواع الآبار غير معروف.")
    if list(statuses_table) != list(ALL_STATUSES):
        errors.append("جدول رموز حالات الآبار غير معروف.")
    if list(depth_table) != list(DEPTH_BINS):
        errors.append("جدول رموز تبويب العمق غير معروف.")
    if not sources_table:
        errors.append("كتلة الآبار بلا جدول مصادر الحالة.")

    status_counts = {status: 0 for status in ALL_STATUSES}
    type_counts: dict[str, int] = {}
    depth_counts: dict[str, dict[str, int]] = {}
    resolved = 0
    seen: set[tuple[float, float, int]] = set()
    for point in points:
        if not isinstance(point, list) or len(point) != len(POINT_FIELDS):
            errors.append("كتلة الآبار فيها نقطة لا تطابق ترتيب الحقول المعلن.")
            break
        lat, lon, type_i, status_i, depth_i, source_i = point
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            errors.append("كتلة الآبار فيها نقطة بلا إحداثيات صالحة.")
            break
        if not (bbox.get("west", 0) <= lon <= bbox.get("east", 0)
                and bbox.get("south", 0) <= lat <= bbox.get("north", 0)):
            errors.append(f"كتلة الآبار فيها نقطة خارج الحدود: {lat},{lon}.")
            break
        if not (0 <= type_i < len(types_table)):
            errors.append("كتلة الآبار فيها رمز نوع خارج جدوله.")
            break
        if not (0 <= status_i < len(statuses_table)):
            errors.append("كتلة الآبار فيها رمز حالة خارج جدوله.")
            break
        if not (-1 <= depth_i < len(depth_table)):
            errors.append("كتلة الآبار فيها رمز عمق خارج جدوله.")
            break
        if not (0 <= source_i < len(sources_table)):
            errors.append("كتلة الآبار فيها رمز مصدر حالة خارج جدوله.")
            break
        # التكرار مسموح ومُعلن: السجل نفسه يحمل صفوفًا متطابقة في الإحداثيات
        # والنوع والحالة، وهي صفوف منفصلة في المصدر لا خطأ في البناء. تُعدّ
        # وتُبلَّغ في selection.duplicateRecords بدل أن تُحذف بصمت.
        seen.add((lat, lon, type_i, status_i, depth_i, source_i))
        well_type = types_table[type_i]
        status = statuses_table[status_i]
        type_counts[well_type] = type_counts.get(well_type, 0) + 1
        if well_type == "dug":
            status_counts[status] += 1
            if status in resolved_statuses:
                resolved += 1
        if depth_i >= 0:
            depth_counts.setdefault(well_type, {name: 0 for name in DEPTH_BINS})
            depth_counts[well_type][depth_table[depth_i]] += 1

    declared = wells.get("statusCounts") or {}
    if isinstance(declared, dict) and declared != status_counts:
        errors.append("كتلة الآبار: عدّ الحالات المعلن لا يطابق نقاطها المحفورة.")
    if isinstance(wells.get("typeCounts"), dict) and wells["typeCounts"] != type_counts:
        errors.append("كتلة الآبار: عدّ الأنواع المعلن لا يطابق نقاطها.")
    if isinstance(wells.get("resolvedCount"), int) and wells["resolvedCount"] != resolved:
        errors.append("كتلة الآبار: عدد النقاط المحلولة المعلن لا يطابق نقاطها.")
    by_type = wells.get("byType") or {}
    for well_type, block in by_type.items():
        if not isinstance(block, dict):
            errors.append(f"كتلة الآبار: byType[{well_type}] ليس كتلة.")
            continue
        if block.get("count") != type_counts.get(well_type, 0):
            errors.append(f"كتلة الآبار: عدّ النوع {well_type} لا يطابق نقاطه.")
        bins = block.get("depthBins") or {}
        unbinned = block.get("depthUnbinned")
        if not isinstance(unbinned, int):
            errors.append(f"كتلة الآبار: النوع {well_type} بلا عدّ نقاط بلا تبويب عمق.")
        elif sum(bins.values()) + unbinned != block.get("count"):
            errors.append(f"كتلة الآبار: تبويبات عمق النوع {well_type} لا تجمع إلى عدده.")
        for name in bins:
            if name not in DEPTH_BINS:
                errors.append(f"كتلة الآبار: تبويب عمق غير معروف {name!r}.")
        cross = block.get("statusByDepth") or {}
        cross_unbinned = block.get("statusByDepthUnbinned") or {}
        declared_status = block.get("statusCounts") or {}
        for status in declared_status:
            row_total = sum((cross.get(status) or {}).values()) + (cross_unbinned.get(status) or 0)
            if row_total != declared_status.get(status):
                errors.append(
                    f"كتلة الآبار: جدول الحالة×العمق للنوع {well_type} لا يجمع إلى عدّ الحالة {status}."
                )
                break
    baseline = payload.get("wellBaseline") or {}
    if isinstance(baseline.get("count"), int) and baseline["count"] != resolved:
        errors.append(
            f"سجل الآبار ({baseline['count']}) لا يساوي عدد النقاط المحلولة في الكتلة ({resolved})."
        )
    return errors


def score_errors(payload: dict[str, Any]) -> list[str]:
    """سطح الدرجة: أي أداة قاس، وبأي مدخلات، وعلى أي دقة، وهل غطّى الحدود.

    الحزمة التي تحمل نتيجة ولا تحمل سطحًا من الستة عوامل نفسها تكون بطاقتها كاذبة،
    والحارس يرفضها بدل أن يتركها تُشحن بجملة لا تصدق.
    """
    from .score import INSTRUMENTS, MAX_NODATA_SHARE, UNITS

    errors: list[str] = []
    score = payload.get("score")
    block = payload.get("wells") or {}
    # السطح مطلوب متى حملت الحزمة نتيجة تُبنى عليها نسبة. حزمة فيها مواقع بلا
    # حالة (عمران) لا تدّعي نسبة، فلا يُطلب منها سطح.
    has_outcomes = isinstance(block.get("resolvedCount"), int) and block["resolvedCount"] > 0
    if score is None:
        if has_outcomes:
            errors.append("الحزمة تحمل نتيجة آبار بلا سطح درجة: البطاقة تعد بستة عوامل ولا سطح يصدّقها.")
        return errors

    if payload.get("weights"):
        errors.append(
            "الحزمة تحمل جدول أوزان أرضيًا بجانب سطح من النموذج: مصدران يقولان كيف تُصنع الدرجة."
        )

    instrument = score.get("instrument")
    if instrument not in INSTRUMENTS:
        errors.append(
            f"سطح الدرجة بلا أداة قياس معروفة (instrument): {instrument!r}. "
            f"المسموح {', '.join(INSTRUMENTS)}، ولا قيمة افتراضية."
        )

    provenance = score.get("provenance") or {}
    kind = provenance.get("kind")
    if kind not in SCORE_KINDS:
        errors.append(f"سطح الدرجة بلا نوع معروف في مصدره: {kind!r}.")
    factors = provenance.get("factors")
    if not isinstance(factors, list) or not factors:
        errors.append("سطح الدرجة بلا قائمة عوامل: لا يُعرف من أي مدخلات بُني.")
    weights = provenance.get("weights")
    if not isinstance(weights, dict) or not weights:
        errors.append("سطح الدرجة بلا أوزان معلنة.")
    elif isinstance(factors, list) and factors and set(weights) != set(factors):
        errors.append("أوزان سطح الدرجة لا تطابق قائمة عوامله.")
    if not isinstance(provenance.get("intercept"), (int, float)):
        errors.append("سطح الدرجة بلا حد ثابت معلن (intercept).")
    standardisation = provenance.get("standardisation")
    if not isinstance(standardisation, dict):
        errors.append(
            "سطح الدرجة بلا تعيير مدخلاته (standardisation): متوسط وانحراف كل عامل مطلوبان، "
            "فبلا هما لا يمكن إعادة بناء الدرجة من الأوزان."
        )
    elif isinstance(factors, list) and factors:
        order = standardisation.get("order")
        if order != list(factors):
            errors.append("ترتيب عوامل التعيير لا يطابق ترتيب العوامل في الأوزان.")
        for field in ("mean", "sd", "units"):
            block = standardisation.get(field)
            if not isinstance(block, dict) or set(block) != set(factors):
                errors.append(f"تعيير السطح ناقص {field} لأحد عوامله الستة.")
        sd = standardisation.get("sd") or {}
        for factor, value in sd.items():
            if not isinstance(value, (int, float)) or value <= 0:
                errors.append(f"انحراف العامل {factor} غير صالح ({value!r}).")
    if has_outcomes and kind != "six-factor-refit":
        errors.append(
            f"الحزمة تحمل نتيجة آبار وسطحها من نوع {kind!r} لا من الستة عوامل المُعاد ضبطها."
        )

    unit = (score.get("values") or {}).get("unit")
    if unit not in UNITS:
        errors.append(f"سطح الدرجة بوحدة قيمة غير معروفة: {unit!r}. المسموح {', '.join(UNITS)}.")
    if (score.get("values") or {}).get("notProbability") is not True:
        errors.append("سطح الدرجة لا يعلن أنه ليس احتمالًا، والقيمة قد تُقرأ كنسبة نجاح.")

    coverage = score.get("coverage") or {}
    missing_share = coverage.get("missingShare")
    if not isinstance(missing_share, (int, float)):
        errors.append("سطح الدرجة بلا نسبة خلايا فارغة معلنة.")
    elif missing_share > MAX_NODATA_SHARE:
        errors.append(
            f"سطح الدرجة ناقص: {float(missing_share) * 100:.1f}% من خلاياه داخل الحدود بلا قيمة، "
            f"والحد {MAX_NODATA_SHARE * 100:.0f}%."
        )
    if not isinstance(coverage.get("nativeResolutionDeg"), (int, float)) or coverage["nativeResolutionDeg"] <= 0:
        errors.append("سطح الدرجة بلا دقة أصلية معلنة في تغطيته.")
    if not isinstance(coverage.get("resampling"), str) or not coverage["resampling"].strip():
        errors.append("سطح الدرجة لا يقول كيف أُعيدت معاينته على شبكة الحزمة (resampling).")

    cuts = score.get("rankCuts")
    if not isinstance(cuts, list) or len(cuts) != 2 or not all(isinstance(c, (int, float)) for c in cuts):
        errors.append("سطح الدرجة بلا قطعتي رتبة (rankCuts) معلنتين.")
    elif not (0 < cuts[0] < cuts[1] < 100):
        errors.append(f"قطعا الرتبة غير مرتبين أو خارج 0–100: {cuts}.")

    gaps = (payload.get("wells") or {}).get("gaps")
    if isinstance(gaps, str) and "سطح الدرجة" not in gaps:
        errors.append("سطر الفجوات لا يذكر نسبة الخلايا الفارغة في سطح الدرجة.")
    return errors

ROCK_LAYER_KEY = "rock-class"


def rock_errors(payload: dict[str, Any]) -> list[str]:
    """طبقة صنف الصخر: كل رمز فيها يجب أن يكون في التربيط المعلن.

    رمز بلا اسم يعني خلية ستُعرض بلا معنى، أو أسوأ: تُعرض بالرقم. والتربيط
    يُشحن مع الحزمة كي لا يثبّت التطبيق أسماء الأصناف في شيفرته.
    """
    errors: list[str] = []
    layer = next((item for item in payload.get("layers") or []
                  if item.get("key") == ROCK_LAYER_KEY), None)
    classes = payload.get("rockClasses")
    if layer is None:
        if classes:
            errors.append("الحزمة تحمل تربيط أصناف صخرية بلا طبقة rock-class.")
        return errors
    if not isinstance(classes, dict) or not classes:
        errors.append("طبقة rock-class بلا تربيط أصناف (rockClasses): الرمز بلا اسم لا يُعرض.")
        return errors
    if layer.get("classKind") != "lithological-group":
        errors.append(
            "طبقة rock-class يجب أن تُعلن أنها مجموعة ليثولوجية لا تكوين صخري؛ "
            "GLiM لا يحلّ إلى تكوينات مسمّاة."
        )
    known = set(classes)
    for code, entry in classes.items():
        if not isinstance(entry, dict) or not entry.get("nameAr"):
            errors.append(f"تربيط الصنف {code} بلا اسم عربي.")
    unknown: set[int] = set()
    for value in layer.get("values") or []:
        if not isinstance(value, int):
            errors.append("طبقة rock-class تحمل قيمة غير صحيحة: الرموز أعداد صحيحة لا كسور.")
            break
        if str(value) not in known:
            unknown.add(value)
    if unknown:
        errors.append(
            f"طبقة rock-class فيها رموز خارج التربيط: {sorted(unknown)}. "
            "رمز لا اسم له لا يُعرض ولا يُخمَّن."
        )
    return errors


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
        native = layer.get("nativeResolutionDeg")
        if not isinstance(native, (int, float)) or native <= 0:
            errors.append(
                f"الطبقة «{layer.get('key')}» بلا دقة أصلية معلنة (nativeResolutionDeg). "
                "الدقة التي حُسبت عليها الطبقة لا تُستنتج من شبكة الحزمة."
            )
        elif cell and native < cell * (1 - 1e-9):
            errors.append(
                f"الطبقة «{layer.get('key')}» تدّعي دقة أدق من شبكة الحزمة: "
                f"{native}° على خلية {cell}°."
            )
    # المحرك في التطبيق يرفض إعطاء درجة بلا طبقة geology، فالحزمة التي لا تحملها
    # حزمة لا تستطيع أن تعمل في منطقتها. الحارس يسمّي الطبقة الناقصة.
    layer_keys = {layer.get("key") for layer in layers}
    for required_key in ("potential", "geology"):
        if required_key not in layer_keys:
            errors.append(
                f"الحزمة بلا طبقة «{required_key}»: المحرك لا يعطي درجة بدونها، "
                "فلا تُشحن حزمة يُرفض فيها كل نقطة."
            )
    kinds = {layer.get("kind") for layer in layers}
    if "potential" not in kinds:
        errors.append("الحزمة بلا طبقة أولوية.")
    if "mask" not in kinds:
        errors.append("الحزمة بلا طبقة حجب.")
    baseline = payload.get("wellBaseline") or {}
    if not isinstance(baseline.get("count"), int) or baseline.get("count") < 0:
        errors.append("سجل الآبار غير صالح.")
    errors.extend(grid_consistency_errors(payload))
    errors.extend(rock_errors(payload))
    errors.extend(wells_errors(payload))
    errors.extend(score_errors(payload))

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
