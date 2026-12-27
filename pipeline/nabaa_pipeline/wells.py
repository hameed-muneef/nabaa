"""كتلة الآبار ذات النتيجة، وسطح الدرجة الذي ينتجه النموذج.

سبب وجود الملف: حزمة عمران حملت طبقة مرجعية بلا نتيجة، فلا تصلح لمعايرة ولا لحكم
محلي. الكتلة هنا تحمل النتيجة نفسها: نوع البئر وحالته ومصدر الحالة.

القواعد التي تُفرض هنا، ويفرضها الحارس في package.py مرة ثانية:
- البئر الذي يخرج عن حدود الحزمة لا يُكتب فيها.
- ما يُعدّ «محلولًا» يُعلن في الكتلة (`resolvedStatuses`)، ولا يُترك للقارئ يخمّنه.
- البئر بلا نوع معروف لا يدخل الحزمة: نوع فارغ يعني سجلًا لا يُعرف ما هو.
- عدّ الأساس (wellBaseline.count) يجب أن يساوي عدد النقاط المحلولة في الكتلة.
"""

from __future__ import annotations

import csv
from typing import Any, Iterable

RESOLVED_STATUSES = ("dry", "operating")
ALL_STATUSES = ("dry", "operating", "abandoned", "intermittent", "blank")
WELL_TYPES = ("dug", "bore", "dug_bore", "monitoring", "other")

BLOCK_FIELDS = ("id", "lat", "lon", "wellType", "status", "statusSource")


def _number(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _flagged(value: Any) -> bool:
    return str(value).strip() in ("1", "1.0", "true", "True")


def read_register(path: str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def select(
    rows: Iterable[dict[str, Any]],
    bbox: dict[str, float],
    *,
    resolved_statuses: tuple[str, ...] = RESOLVED_STATUSES,
    types: tuple[str, ...] = ("dug",),
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """يختار من السجل ما يدخل الكتلة، ويعيد معه ما استُبعد ولماذا.

    الاختيار بـcounts_in_rate لا بإعادة تفسير الحالة: العلم في الملف هو ما يجعل
    المقام قابلًا لإعادة البناء بلا تخمين. والحالة تُفحص مرة أخرى هنا، فإن جاء
    العلم على حالة غير محلولة يُرفض السجل بدل أن يُقبل بصمت.
    """
    picked: list[dict[str, Any]] = []
    stats = {"rows": 0, "outside": 0, "unflagged": 0, "badType": 0,
             "unresolvedStatus": 0, "noCoords": 0, "otherType": 0}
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
        if not _flagged(row.get("counts_in_rate")):
            stats["unflagged"] += 1
            continue
        well_type = (row.get("well_type") or "").strip()
        if well_type not in WELL_TYPES:
            stats["badType"] += 1
            continue
        if types and well_type not in types:
            # البطاقة تعدّ المحفور وحده: بئر إنتاج محفور. غير المحفور لا يدخل
            # البسط ولا المقام، فلا يُشحن في الكتلة ويُحسب على غيره.
            stats["otherType"] = stats.get("otherType", 0) + 1
            continue
        status = (row.get("status") or "").strip()
        if status not in resolved_statuses:
            stats["unresolvedStatus"] += 1
            continue
        source = (row.get("status_source") or "").strip()
        if not source:
            # حالة بلا مصدر ليست حالة موثّقة.
            stats["unresolvedStatus"] += 1
            continue
        picked.append(
            {
                "id": str(row["id"]).strip(),
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "wellType": well_type,
                "status": status,
                "statusSource": source,
            }
        )
    picked.sort(key=lambda item: item["id"])
    return picked, stats


def build_block(
    points: list[dict[str, Any]],
    *,
    source: str,
    source_date: str,
    bbox: dict[str, float],
    rows_in_source_file: int,
    resolved_statuses: tuple[str, ...] = RESOLVED_STATUSES,
    selection: dict[str, int] | None = None,
) -> dict[str, Any]:
    status_counts: dict[str, int] = {}
    type_counts: dict[str, int] = {}
    for point in points:
        status_counts[point["status"]] = status_counts.get(point["status"], 0) + 1
        type_counts[point["wellType"]] = type_counts.get(point["wellType"], 0) + 1
    resolved = sum(status_counts.get(status, 0) for status in resolved_statuses)
    return {
        "count": len(points),
        "resolvedCount": resolved,
        "resolvedStatuses": list(resolved_statuses),
        "wellTypes": sorted(type_counts),
        "statusCounts": status_counts,
        "typeCounts": type_counts,
        "source": source,
        "sourceDate": source_date,
        "bbox": dict(bbox),
        "rowsInSourceFile": rows_in_source_file,
        "selection": selection or {},
        "gaps": (
            "الحالة مصدرها خريطة مسح لا زيارة ميدانية، وstatus_source في كل نقطة يقول من أين "
            "جاءت. المهجور والمتقطع والفراغ ليست نتيجة عن الماء: لا تدخل البسط ولا المقام، "
            "لأن السجل لا يقول لماذا هُجر البئر، فالبئر المعطّل والبئر الفاشل لا يُفرَّقان. "
            "لا عمق ولا منسوب ولا ملوحة في هذه الكتلة؛ مصدرها لا يحملها."
        ),
        "points": points,
    }
