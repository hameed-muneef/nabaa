"""طبقة صنف الصخر: تُقرأ من شبكة GLiM المسلَّمة وتُعاين على شبكة الحزمة.

ثلاثة أشياء يجب أن تبقى صادقة هنا:
- الصنف صنف صخري عريض (مجموعة ليثولوجية) لا تكوين مسمّى. GLiM بمقياس
  1:3,750,000 لا يستطيع أن يقول «حجر عمران الجيري»، وأقصى ما يقوله «صخور
  رسوبية كربوناتية». الطبقة تُعلن ذلك في وصفها.
- القيم رموز صحيحة، فالمعاينة أقرب جار لا استيفاء ثنائي: استيفاء بين صنفين
  ينتج صنفًا ثالثًا لم يقله أحد.
- الحدود: خلية حزمة تقع خارج شبكة الأصناف تُعدّ وتُبلَّغ، لا تُملأ بصمت.
"""

from __future__ import annotations

import json
from typing import Any

# رمز «لا مضلع GLiM هنا» في التسليم.
NO_POLYGON = 0


def load_mapping(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        mapping = json.load(handle)
    for key in ("code_to_class", "class_names_ar"):
        if key not in mapping:
            raise ValueError(f"ملف تربيط أصناف الصخر ناقص {key}.")
    return mapping


def load_class_grid(path: str) -> dict[str, Any]:
    """يقرأ شبكة الأصناف: رأس `#` ثم صفوف فيها lat وlon والرمز.

    المراكز تُقرأ من الصفوف لا من حساب الحدود: التسليم قد يعلن حدودًا لا تساوي
    العرض × الخلية بالضبط، وحسابها يعطي إزاحة نصف خلية على الحد.
    """
    header: dict[str, str] = {}
    rows: list[tuple[float, float, int]] = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                body = line.lstrip("#").strip()
                for token in body.split():
                    if "=" in token:
                        key, value = token.split("=", 1)
                        header[key] = value
                continue
            if line.lower().startswith("row,"):
                columns = line.split(",")
                lat_i = columns.index("lat")
                lon_i = columns.index("lon")
                code_i = columns.index("rock_code")
                continue
            parts = line.split(",")
            rows.append((float(parts[lat_i]), float(parts[lon_i]), int(parts[code_i])))
    if not rows:
        raise ValueError("شبكة أصناف الصخر فارغة.")
    cell = float(header.get("cell_deg", 0)) or abs(rows[0][1] - rows[1][1])
    return {"rows": rows, "cell": cell, "header": header}


def resample_nearest(
    grid: dict[str, Any],
    west: float,
    south: float,
    east: float,
    north: float,
    width: int,
    height: int,
) -> tuple[list[int], dict[str, Any]]:
    """أقرب جار: مركز خلية الحزمة ← مركز خلية الأصناف الأقرب."""
    cell = grid["cell"]
    lats = [row[0] for row in grid["rows"]]
    lons = [row[1] for row in grid["rows"]]
    north0, south0 = max(lats), min(lats)
    west0, east0 = min(lons), max(lons)
    index = {(round((north0 - lat) / cell), round((lon - west0) / cell)): code
             for lat, lon, code in grid["rows"]}
    cols = round((east0 - west0) / cell) + 1
    rows_n = round((north0 - south0) / cell) + 1

    cell_x = (east - west) / width
    cell_y = (north - south) / height
    values: list[int] = []
    outside = 0
    outside_examples: list[dict[str, float]] = []
    for row in range(height):
        lat = north - (row + 0.5) * cell_y
        for col in range(width):
            lon = west + (col + 0.5) * cell_x
            src_col = round((lon - west0) / cell)
            src_row = round((north0 - lat) / cell)
            code = index.get((src_row, src_col))
            # خارج الشبكة يعني أيضًا خلية أبعد من نصف خلية عن أي مركز معلن.
            if (
                code is None
                or src_col < 0
                or src_row < 0
                or src_col >= cols
                or src_row >= rows_n
            ):
                outside += 1
                if len(outside_examples) < 5:
                    outside_examples.append({"lat": round(lat, 6), "lon": round(lon, 6)})
                values.append(NO_POLYGON)
                continue
            values.append(code)

    histogram: dict[str, int] = {}
    for code in values:
        histogram[str(code)] = histogram.get(str(code), 0) + 1
    report = {
        "cells": width * height,
        "outsideCells": outside,
        "outsideShare": round(outside / (width * height), 6),
        "outsideExamples": outside_examples,
        "nativeResolutionDeg": cell,
        "sourceGrid": [cols, rows_n],
        "codes": histogram,
    }
    return values, report


def unknown_codes(values: list[int], mapping: dict[str, Any]) -> list[int]:
    known = {int(code) for code in mapping["code_to_class"]}
    return sorted({code for code in values if code not in known})


def describe(mapping: dict[str, Any], code: int) -> str:
    return mapping["class_names_ar"].get(mapping["code_to_class"].get(str(code), ""), "غير معروف")
