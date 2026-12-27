"""سطح الدرجة: يُقرأ من تسليم النموذج ويُعاين على شبكة الحزمة.

لماذا لا يُشتق هنا: سطح الأولوية تركيب ستة عوامل بأوزان مُعاد ضبطها. لو اشتُقّ
لصنعاء من التضاريس وحدها لحملت الحزمة درجة من مدخلات مختلفة وكتبت البطاقة نفس
الجملة عن الستة عوامل، فتكون الجملة كاذبة في منطقة كاملة.

ثلاثة أشياء يجب أن تبقى صادقة في هذا الملف:
- دقة السطح الأصلية. التسليم 0.005°، والحزمة 0.0015°، فيُعلن الاثنان معًا: أن
  الطبقة تحمل 0.005 لا 0.0015، وأنها أُعيدت معاينتها ثنائيًا (bilinear).
- وحدة القيمة. القيم فهرس رتبة 0–100 لا احتمال مضروب في مئة؛ لا تُعاد سَويّة.
- نسبة الخلايا الفارغة. صفرها يُكتب أيضًا، مع سببه.
"""

from __future__ import annotations

import json
from typing import Any

# نسبة الخلايا الفارغة داخل الحدود التي تُبطل الحزمة. سطح نصفه فارغ سيُطبع فوقه
# درجة لخلايا لم تُحسب.
MAX_NODATA_SHARE = 0.02

# أدوات القياس المسموحة. أداتان مختلفتان (انحدار لوجستي مُعاد ضبطه، ومؤشر يدوي)
# لا تُكتبان في الحزمة بالاسم نفسه.
INSTRUMENTS = ("refit_logistic", "hand_weighted_index")
UNITS = ("rank-index-0-100",)


def load_csv_grid(path: str) -> dict[str, Any]:
    """يقرأ تسليم CSV: رأس `# key=value` ثم صفوف القيم.

    الصيغة مقصودة: الرأس يحمل الشبكة والحدود والوحدة والأوزان، فيُتحقق منها بدل
    أن تُفترض. ملف قيمه لا تقول من أين جاءت ولا بأي وحدة ليست قيمة تُشحن.
    """
    header: dict[str, str] = {}
    rows: list[list[float]] = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            if line.startswith("#"):
                body = line.lstrip("#").strip()
                tokens = body.split()
                index = 0
                while index < len(tokens) and "=" in tokens[index]:
                    key, value = tokens[index].split("=", 1)
                    header[key.strip()] = value.strip()
                    index += 1
                if index < len(tokens) and header:
                    # بقيّة السطر وصف للقيمة الأخيرة، لا مفتاح جديد.
                    last = list(header)[-1]
                    header[last] = header[last] + " " + " ".join(tokens[index:])
                elif index == 0 and ":" in body:
                    key, value = body.split(":", 1)
                    header.setdefault(key.strip(), value.strip())
                # سطر الأوزان يبدأ بكلمات لا مفاتيح: يُقرأ من نصّه.
                if "weights" in body and "{" in body and "}" in body:
                    blob = body[body.index("{") : body.index("}") + 1]
                    header.setdefault("weights", blob)
                continue
            rows.append([float(item) for item in line.split(",") if item.strip()])

    required = ("width", "height", "bbox_west", "bbox_south", "bbox_east", "bbox_north", "cell_size_deg")
    missing = [key for key in required if key not in header]
    if missing:
        raise ValueError(f"رأس ملف السطح ناقص: {', '.join(missing)}.")
    width = int(header["width"])
    height = int(header["height"])
    if len(rows) != height or any(len(row) != width for row in rows):
        raise ValueError(
            f"ملف السطح لا يطابق رأسه: أعلن {width}×{height} وجاء "
            f"{len(rows)} صفًا بعروض {sorted({len(r) for r in rows})}."
        )
    weights = {}
    for line in header.get("weights", "").strip("{} ").split(","):
        if "=" in line:
            key, value = line.split("=", 1)
            weights[key.strip().strip('"')] = float(value)
    factors = []
    for item in header.get("factors", "").split(","):
        item = item.strip()
        if item:
            factors.append(item.split()[0])
    return {
        "header": header,
        "values": rows,
        "width": width,
        "height": height,
        "bbox": {
            "west": float(header["bbox_west"]),
            "south": float(header["bbox_south"]),
            "east": float(header["bbox_east"]),
            "north": float(header["bbox_north"]),
        },
        "cell": float(header["cell_size_deg"]),
        "nodata": float(header.get("nodata", "-9999")),
        "weights": weights,
        "factors": factors,
        "unit": header.get("values", ""),
    }


def _bilinear(grid: dict[str, Any], lon: float, lat: float) -> float | None:
    """معاينة ثنائية على شبكة المصدر، ومراكز الخلايا هي نقاط الإسناد."""
    bbox = grid["bbox"]
    cell = grid["cell"]
    fx = (lon - bbox["west"]) / cell - 0.5
    fy = (bbox["north"] - lat) / cell - 0.5
    # عند حدّ المصدر تُثبَّت القيمة على أقرب مركز خلية بدل أن تُترك فارغة:
    # الحزمة وحدود السطح متطابقة، فحلقة الحد ليست نقص بيانات بل حدّ استيفاء.
    if fx < -0.5 or fy < -0.5 or fx > grid["width"] - 0.5 or fy > grid["height"] - 0.5:
        return None
    fx = min(max(fx, 0.0), grid["width"] - 1)
    fy = min(max(fy, 0.0), grid["height"] - 1)
    x0, y0 = int(fx), int(fy)
    x1 = min(x0 + 1, grid["width"] - 1)
    y1 = min(y0 + 1, grid["height"] - 1)
    tx, ty = fx - x0, fy - y0
    values = grid["values"]
    nodata = grid["nodata"]
    corners = [values[y0][x0], values[y0][x1], values[y1][x0], values[y1][x1]]
    if any(value == nodata for value in corners):
        return None
    top = corners[0] * (1 - tx) + corners[1] * tx
    bottom = corners[2] * (1 - tx) + corners[3] * tx
    return top * (1 - ty) + bottom * ty


def resample_to_grid(
    grid: dict[str, Any],
    west: float,
    south: float,
    east: float,
    north: float,
    width: int,
    height: int,
) -> tuple[list[float], dict[str, Any]]:
    """يعاين مركز كل خلية في شبكة الحزمة من شبكة المصدر."""
    bbox = grid["bbox"]
    inside = (
        bbox["west"] <= west + 1e-9 and bbox["east"] >= east - 1e-9
        and bbox["south"] <= south + 1e-9 and bbox["north"] >= north - 1e-9
    )
    if not inside:
        raise ValueError(
            f"السطح لا يغطي نافذة الحزمة: حدوده {bbox} والنافذة {west},{south},{east},{north}."
        )
    cell_x = (east - west) / width
    cell_y = (north - south) / height
    values: list[float] = []
    missing = 0
    for row in range(height):
        lat = north - (row + 0.5) * cell_y
        for col in range(width):
            lon = west + (col + 0.5) * cell_x
            value = _bilinear(grid, lon, lat)
            if value is None:
                missing += 1
                values.append(0.0)
            else:
                values.append(value)
    report = {
        "cells": width * height,
        "missingCells": missing,
        "missingShare": round(missing / (width * height), 6),
        "nativeResolutionDeg": grid["cell"],
        "sourceGrid": [grid["width"], grid["height"]],
        "nodataValue": grid["nodata"],
    }
    return values, report


def check_coverage(report: dict[str, Any], limit: float = MAX_NODATA_SHARE) -> list[str]:
    """يرفض السطح الذي فُقد أكثر من الحد داخل الحدود."""
    share = float(report.get("missingShare") or 0)
    if share > limit:
        return [
            f"سطح الدرجة ناقص: {report.get('missingCells')} خلية من {report.get('cells')} "
            f"({share * 100:.1f}%) بلا قيمة داخل الحدود، والحد المسموح {limit * 100:.0f}%. "
            "سطح نصفه فارغ يُطبع فوقه درجة لخلايا لم تُحسب."
        ]
    return []


def read_sidecar(path: str) -> dict[str, Any]:
    """ملف النموذج الجانبي: الأوزان المعيارية والقطع الثالثية."""
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)
