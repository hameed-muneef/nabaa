"""كتلة الآبار ذات النتيجة: الحالة والنوع وعمق الحفر.

سبب وجود الملف: حزمة عمران حملت طبقة مرجعية بلا نتيجة، فلا تصلح لمعايرة ولا لحكم
محلي. الكتلة هنا تحمل النتيجة نفسها: نوع البئر وحالته ومصدر الحالة.

القواعد التي تُفرض هنا، ويفرضها الحارس في package.py مرة ثانية:
- البئر الذي يخرج عن حدود الحزمة لا يُكتب فيها.
- ما يُعدّ «محلولًا» يُعلن في الكتلة (`resolvedStatuses`)، ولا يُترك للقارئ يخمّنه.
- كل الحالات الخمس تُحفظ: المهجور والمتقطع والفراغ تُعدّ ولا تدخل المعدل.
- كل الأنواع تُحفظ: المحفور للنتيجة، والمنسوب للحفر (bore) لحكاية العمق.
- النقطة تُكتب مصفوفة أرقام بترتيب معلن (`pointFields`) مع جداول رموز، لا كائنًا
  بأسماء مكرّرة: 14,100 نقطة بصيغة الكائنات تعني مئات الكيلوبايت من أسماء الحقول.
"""

from __future__ import annotations

import csv
from typing import Any, Iterable

RESOLVED_STATUSES = ("dry", "operating")
ALL_STATUSES = ("dry", "operating", "abandoned", "intermittent", "blank")
WELL_TYPES = ("dug", "bore", "dug_bore", "monitoring", "other")
DEPTH_BINS = ("lt100", "100-200", "200-400", "gt400")

# تبويب العمق في السجل القديم مختلط: بعض حدوده متداخلة ('>60' يمتد إلى ما لا
# نهاية، ويتقاطع مع '100-200' و'200-400'). ما لا يقع في تبويب واحد لا يُخمَّن:
# يُعدّ في depthUnbinned ويُعلن.
DEPTH_SOURCE_BINS = {
    "<30": "lt100",
    "30-60": "lt100",
    "<100": "lt100",
    "100-200": "100-200",
    "200-400": "200-400",
    ">400": "gt400",
}

POINT_FIELDS = ("lat", "lon", "wellType", "status", "depthClass", "statusSource")


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _flagged(value: Any) -> bool:
    return str(value).strip() in ("1", "1.0", "true", "True")


def _normalise_type(raw: Any) -> str | None:
    value = (raw or "").strip()
    if value in WELL_TYPES:
        return value
    return None


def _normalise_status(raw: Any) -> str:
    value = (raw or "").strip()
    return value if value in ALL_STATUSES else "blank"


def read_register(path: str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def read_depth_by_id(path: str) -> dict[str, str]:
    """تبويب العمق من عمود v1.2.0 الأصلي، مفتاحه المعرّف نفسه.

    المعرّفات في ملف العمق هي معرّفات السجل حرفًا بحرف (14,100 معرّفًا، كلها
    فريدة، وتقاطع تام)، فالربط صفًّا بصف بلا إحداثيات ولا غموض. الخلية الفارغة
    تعني «لا فئة» لا «لم يُطابق».
    """
    out: dict[str, str] = {}
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            identifier = (row.get("id") or "").strip()
            code = (row.get("depth_class") or "").strip()
            if not identifier:
                continue
            out[identifier] = DEPTH_SOURCE_BINS.get(code, "") if code else ""
    return out


def read_depth_classes(path: str) -> dict[tuple[float, float], str]:
    """تبويب العمق من السجل القديم، مفتاحه الإحداثيات لا المعرّف.

    المعرّفات في السجلين لا تتقاطع إطلاقًا (صفر من 14,100)، فالربط بالمعرّف
    مستحيل. الربط بالإحداثيات إلى أربع منازل (نحو 11 مترًا) يطابق 9,713 سجلًا،
    وهو ربط يُعلن في مصدر الحقل ولا يُخفى.
    """
    out: dict[tuple[float, float], str] = {}
    with open(path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            lat, lon = _number(row.get("lat")), _number(row.get("lon"))
            code = (row.get("depth_class") or "").strip()
            if lat is None or lon is None or not code:
                continue
            key = (round(lat, 4), round(lon, 4))
            # تعارض تبويبين على النقطة نفسها يعني أن الربط ليس يقينًا: تُترك مجهولة.
            out[key] = DEPTH_SOURCE_BINS.get(code, "") if key not in out else ""
    return out


def select(
    rows: Iterable[dict[str, Any]],
    bbox: dict[str, float],
    *,
    depth_by_coord: dict[tuple[float, float], str] | None = None,
    depth_by_id: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """يختار من السجل ما يدخل الكتلة، ويعيد معه ما استُبعد ولماذا.

    كل بئر داخل الحدود بنوع معروف يدخل الكتلة، أيًّا كانت حالته: المهجور
    والمتقطع والفراغ تُعدّ ولا تدخل المعدل. الحالة تُقبل كما هي، والنص الفارغ
    يصير `blank` لا يُحذف.
    """
    picked: list[dict[str, Any]] = []
    stats = {"rows": 0, "outside": 0, "badType": 0, "noCoords": 0, "withDepth": 0}
    for row in rows:
        stats["rows"] += 1
        lat = _number(row.get("lat"))
        lon = _number(row.get("lon"))
        if lat is None or lon is None:
            stats["noCoords"] += 1
            continue
        if not (bbox["west"] <= lon <= bbox["east"] and bbox["south"] <= lat <= bbox["north"]):
            stats["outside"] += 1
            continue
        well_type = _normalise_type(row.get("well_type"))
        if well_type is None:
            stats["badType"] += 1
            continue
        status = _normalise_status(row.get("status"))
        source = (row.get("status_source") or "").strip() or "unspecified"
        depth = ""
        if depth_by_id is not None:
            depth = depth_by_id.get(str(row["id"]).strip(), "")
            if depth:
                stats["withDepth"] += 1
        elif depth_by_coord:
            depth = depth_by_coord.get((round(lat, 4), round(lon, 4)), "")
            if depth:
                stats["withDepth"] += 1
        picked.append(
            {
                "id": str(row["id"]).strip(),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "wellType": well_type,
                "status": status,
                "statusSource": source,
                "depthClass": depth,
                # قرار المعدل يُقرأ من علم السجل، لا من إعادة تفسير الحالة.
                "countsInRate": _flagged(row.get("counts_in_rate")),
            }
        )
    picked.sort(key=lambda item: item["id"])
    # صفوف المصدر المتطابقة في كل ما نحمله تُعدّ وتُعلن، لا تُحذف.
    signatures = [
        (point["lat"], point["lon"], point["wellType"], point["status"],
         point["depthClass"], point["statusSource"])
        for point in picked
    ]
    stats["duplicateRecords"] = len(signatures) - len(set(signatures))
    return picked, stats


def _encode_points(points: list[dict[str, Any]]) -> tuple[list[list[Any]], dict[str, Any]]:
    sources = sorted({point["statusSource"] for point in points})
    source_index = {name: index for index, name in enumerate(sources)}
    type_index = {name: index for index, name in enumerate(WELL_TYPES)}
    status_index = {name: index for index, name in enumerate(ALL_STATUSES)}
    depth_index = {name: index for index, name in enumerate(DEPTH_BINS)}
    encoded = [
        [
            point["lat"],
            point["lon"],
            type_index[point["wellType"]],
            status_index[point["status"]],
            depth_index.get(point["depthClass"], -1),
            source_index[point["statusSource"]],
        ]
        for point in points
    ]
    tables = {
        "pointFields": list(POINT_FIELDS),
        "wellTypes": list(WELL_TYPES),
        "statuses": list(ALL_STATUSES),
        "depthClasses": list(DEPTH_BINS),
        "statusSources": sources,
    }
    return encoded, tables


def build_block(
    points: list[dict[str, Any]],
    *,
    source: str,
    source_date: str,
    bbox: dict[str, float],
    rows_in_source_file: int,
    resolved_statuses: tuple[str, ...] = RESOLVED_STATUSES,
    selection: dict[str, int] | None = None,
    depth_source: str = "",
) -> dict[str, Any]:
    encoded, tables = _encode_points(points)

    type_counts: dict[str, int] = {}
    by_type: dict[str, dict[str, Any]] = {}
    for well_type in WELL_TYPES:
        subset = [point for point in points if point["wellType"] == well_type]
        if not subset:
            continue
        status_counts = {status: 0 for status in ALL_STATUSES}
        for point in subset:
            status_counts[point["status"]] += 1
        depth_bins = {name: 0 for name in DEPTH_BINS}
        unbinned = 0
        for point in subset:
            if point["depthClass"] in depth_bins:
                depth_bins[point["depthClass"]] += 1
            else:
                unbinned += 1
        # جدول الحالة × تبويب العمق: ادعاء «الضحل يفشل أكثر» جدول تقاطعي لا
        # مجموعان منفصلان. خمس حالات × خمسة تبويبات، زائد ما لا تبويب له.
        status_by_depth = {
            status: {name: 0 for name in DEPTH_BINS} for status in ALL_STATUSES
        }
        status_unbinned = {status: 0 for status in ALL_STATUSES}
        for point in subset:
            if point["depthClass"] in DEPTH_BINS:
                status_by_depth[point["status"]][point["depthClass"]] += 1
            else:
                status_unbinned[point["status"]] += 1
        by_type[well_type] = {
            "count": len(subset),
            "statusCounts": status_counts,
            "depthBins": depth_bins,
            "depthUnbinned": unbinned,
            "statusByDepth": status_by_depth,
            "statusByDepthUnbinned": status_unbinned,
        }
        type_counts[well_type] = len(subset)

    dug = by_type.get("dug", {"statusCounts": {status: 0 for status in ALL_STATUSES}})
    # المعدل يعدّ المحفور وحده: بئر الإنتاج المحفور. غيره يُعدّ في byType ولا
    # يدخل البسط ولا المقام.
    resolved = sum(
        point["wellType"] == "dug"
        and point["countsInRate"]
        and point["status"] in resolved_statuses
        for point in points
    )
    return {
        "count": len(points),
        "resolvedCount": resolved,
        "resolvedStatuses": list(resolved_statuses),
        "wellTypes": sorted(type_counts),
        "typeCounts": type_counts,
        "statusCounts": dict(dug["statusCounts"]),
        "byType": by_type,
        "depthBins": list(DEPTH_BINS),
        "pointFields": tables["pointFields"],
        "codeTables": {
            "wellTypes": tables["wellTypes"],
            "statuses": tables["statuses"],
            "depthClasses": tables["depthClasses"],
            "statusSources": tables["statusSources"],
        },
        "source": source,
        "sourceDate": source_date,
        "depthSource": depth_source,
        "bbox": dict(bbox),
        "rowsInSourceFile": rows_in_source_file,
        "selection": selection or {},
        "gaps": (
            "الحالة مصدرها خريطة مسح لا زيارة ميدانية، وstatus_source في كل نقطة يقول من أين "
            "جاءت. المهجور والمتقطع والفراغ تُعدّ ولا تدخل البسط ولا المقام: السجل لا يقول "
            "لماذا هُجر البئر، فالبئر المعطّل والبئر الفاشل لا يُفرَّقان. تبويب العمق من سجل "
            "قديم رُبط بالإحداثيات إلى أربع منازل (نحو 11 مترًا)، وتبويباته الأصلية متداخلة "
            "(>60 يمتد بلا حد)، فما لم يقع في تبويب واحد يُعدّ في depthUnbinned. "
            "لا منسوب ولا ملوحة في هذه الكتلة؛ مصدرها لا يحملها."
        ),
        "points": encoded,
    }
