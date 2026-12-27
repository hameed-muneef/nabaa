"""حدود المحافظات: geoBoundaries ADM1 (2017)، ونسبة النقطة إلى مضلّعها.

سبب وجود الملف: أرقام المحافظات في ملف الملوحة تحتاج حدودًا مسمّاة، لأن مجموعتين
من الحدود توزّعان الآبار توزيعًا مختلفًا (geoBoundaries هنا، OCHA عند غيرنا).
والحدود تُجلب من المصدر العلني نفسه في كل بناء، فلا تُحفظ نسخة قد تتقادم بلا إعلان.
"""

from __future__ import annotations

import json
import urllib.request

BOUNDARIES = (
    "https://www.geoboundaries.org/data/snapshots/"
    "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/"
    "gbOpen/YEM/ADM1/geoBoundaries-YEM-ADM1.geojson"
)
SOURCE = "geoBoundaries ADM1 (2017)"

Part = tuple[str, list, float, float, float, float]


def load_boundaries(path: str | None = None) -> list[Part]:
    if path:
        with open(path, encoding="utf-8") as handle:
            geo = json.load(handle)
    else:
        # geoBoundaries يردّ 403 على طلب بلا وكيل، فالطلب يُعلن نفسه.
        request = urllib.request.Request(BOUNDARIES, headers={"User-Agent": "nabaa-pipeline/1.0"})
        with urllib.request.urlopen(request, timeout=90) as response:
            geo = json.load(response)
    parts: list[Part] = []
    for feature in geo["features"]:
        name = feature["properties"].get("shapeName")
        geometry = feature["geometry"]
        polygons = (
            geometry["coordinates"]
            if geometry["type"] == "MultiPolygon"
            else [geometry["coordinates"]]
        )
        for polygon in polygons:
            ring = polygon[0]
            xs = [point[0] for point in ring]
            ys = [point[1] for point in ring]
            parts.append((name, ring, min(xs), max(xs), min(ys), max(ys)))
    return parts


def inside(lon: float, lat: float, ring: list) -> bool:
    found = False
    previous = len(ring) - 1
    for current in range(len(ring)):
        x1, y1 = ring[current]
        x2, y2 = ring[previous]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            found = not found
        previous = current
    return found


def governorate(parts: list[Part], lat: float, lon: float) -> str | None:
    for name, ring, west, east, south, north in parts:
        if west <= lon <= east and south <= lat <= north and inside(lon, lat, ring):
            return name
    return None
