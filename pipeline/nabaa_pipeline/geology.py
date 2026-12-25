"""طبقة الجيولوجيا: ترقيم خرائط GLiM إلى شبكة الحزمة.

القراءة من ملف GeoJSON محفوظ في المستودع (data/geology/)، فلا يحتاج البناء شبكة.
الملف ناتج عن pipeline/fetch_glim.py الذي ينزّل GLiM v1.0 من مستودعها العام.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

# تصنيف GLiM من المستوى الأول (Hartmann & Moosdorf 2012).
GLIM_LEVEL1 = {
    "su": "رواسب غير متماسكة",
    "ss": "صخور رسوبية فتاتية",
    "py": "صخور بركانية فتاتية (توف)",
    "sm": "صخور رسوبية مختلطة",
    "sc": "صخور رسوبية كربوناتية",
    "ev": "متبخرات",
    "va": "بركانيات حمضية",
    "vi": "بركانيات متوسطة",
    "vb": "بركانيات قاعدية",
    "pa": "صخور نارية جوفية حمضية",
    "pi": "صخور نارية جوفية متوسطة",
    "pb": "صخور نارية جوفية قاعدية",
    "mt": "صخور متحولة",
    "wb": "مسطحات مائية",
    "ig": "جليد ومثالج",
    "nd": "لا بيانات",
    "pr": "صخور ما قبل الكمبري",
    "cl": "ليثولوجيا مركبة",
}

# ملاءمة كل صنف لتجميع المياه الجوفية، 0-100. قاعدة معلنة، وليست قياسًا.
SUITABILITY = {
    "su": 85, "sc": 80, "vb": 70, "py": 65, "sm": 60, "vi": 60, "ss": 55,
    "cl": 45, "va": 45, "mt": 30, "pr": 30, "pi": 25, "pa": 25, "pb": 20,
    "ev": 15, "wb": 0, "ig": 0, "nd": 0,
}


@dataclass(frozen=True)
class GeologyGrid:
    codes: list[str]
    suitability: list[int]
    counts: dict[str, int]

    @property
    def dominant(self) -> str:
        return max(self.counts.items(), key=lambda item: item[1])[0]


def _rings(geometry: dict) -> list[list[list[float]]]:
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"][0]]
    if geometry["type"] == "MultiPolygon":
        return [polygon[0] for polygon in geometry["coordinates"]]
    return []


def _bbox_of(ring: list[list[float]]) -> tuple[float, float, float, float]:
    xs = [point[0] for point in ring]
    ys = [point[1] for point in ring]
    return min(xs), min(ys), max(xs), max(ys)


def _inside(ring: list[list[float]], lon: float, lat: float) -> bool:
    """اختبار شعاع أفقي: هل النقطة داخل الحلقة؟"""
    inside = False
    count = len(ring)
    for index in range(count):
        x1, y1 = ring[index][0], ring[index][1]
        x2, y2 = ring[(index + 1) % count][0], ring[(index + 1) % count][1]
        if (y1 > lat) != (y2 > lat):
            x_at = x1 + (lat - y1) * (x2 - x1) / (y2 - y1)
            if lon < x_at:
                inside = not inside
    return inside


def load_geojson(path: str) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    features = []
    for feature in data.get("features", []):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") not in ("Polygon", "MultiPolygon"):
            continue
        code = (feature.get("properties") or {}).get("xx") or "nd"
        for ring in _rings(geometry):
            features.append({"code": code, "ring": ring, "bbox": _bbox_of(ring)})
    return features


def rasterize(features: list[dict], west: float, south: float, east: float,
              north: float, width: int, height: int) -> GeologyGrid:
    """يضع كل مركز خلية داخل مضلعه، وإن لم يقع في أي مضلع فالصنف «لا بيانات»."""
    cell_w = (east - west) / width
    cell_h = (north - south) / height
    codes: list[str] = []
    for row in range(height):
        lat = north - (row + 0.5) * cell_h
        for col in range(width):
            lon = west + (col + 0.5) * cell_w
            code = "nd"
            for feature in features:
                minx, miny, maxx, maxy = feature["bbox"]
                if lon < minx or lon > maxx or lat < miny or lat > maxy:
                    continue
                if _inside(feature["ring"], lon, lat):
                    code = feature["code"]
                    break
            codes.append(code)
    counts: dict[str, int] = {}
    for code in codes:
        counts[code] = counts.get(code, 0) + 1
    return GeologyGrid(codes=codes, suitability=[SUITABILITY.get(c, 0) for c in codes], counts=counts)
