"""يبني ملف البنية لنافذة الحزمة: خطوط من DEM + فوالق GEM إن وُجدت داخل النافذة.

    python3 -m nabaa_pipeline.fetch_structure --out data/structure/amran-structure.geojson

يحتاج مفتاح Earth Engine (للـDEM) وشبكة (لـGEM). الملف الناتج يُحفظ في المستودع،
فلا يحتاج بناء الحزمة شبكةً ولا مفتاحًا.
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.request

from .gee_layers import elevation_image, initialize, region
from .structure import extract_lineaments, dem_matrix

GEM_URL = (
    "https://raw.githubusercontent.com/GEMScienceTools/gem-global-active-faults/"
    "master/geojson/gem_active_faults_harmonized.geojson"
)
GEM_SOURCE = (
    "GEM Global Active Faults (harmonized), CC BY-SA — "
    "https://github.com/GEMScienceTools/gem-global-active-faults"
)
DEM_SOURCE = (
    "خطوط مستخرجة آليًا من SRTM 1-arc-second (USGS/SRTMGL1_003) عبر Earth Engine: "
    "تنعيم، كشف حواف Canny، ثم Hough احتمالي، مع تصفية بالطول والاتجاه"
)


def clip_gem(bbox: dict, cache: str) -> list[dict]:
    path = cache
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with urllib.request.urlopen(GEM_URL, timeout=120) as response, open(path, "wb") as handle:
            handle.write(response.read())
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)

    def inside(point):
        return (
            bbox["west"] - 0.05 <= point[0] <= bbox["east"] + 0.05
            and bbox["south"] - 0.05 <= point[1] <= bbox["north"] + 0.05
        )

    def flatten(coords, out):
        if not coords:
            return
        if isinstance(coords[0], (int, float)):
            out.append(coords)
        else:
            for item in coords:
                flatten(item, out)

    selected = []
    for feature in data.get("features", []):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") not in ("LineString", "MultiLineString"):
            continue
        points = []
        flatten(geometry.get("coordinates") or [], points)
        if any(inside(point) for point in points):
            selected.append(feature)
    return selected


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gee-key", default=None)
    parser.add_argument("--west", type=float, default=43.70)
    parser.add_argument("--south", type=float, default=15.65)
    parser.add_argument("--east", type=float, default=44.10)
    parser.add_argument("--north", type=float, default=16.15)
    parser.add_argument("--scale-m", type=int, default=120)
    parser.add_argument("--min-length-m", type=float, default=1500.0)
    parser.add_argument("--out", default="data/structure/amran-structure.geojson")
    parser.add_argument("--gem-cache", default="data/structure/gem_active_faults_harmonized.geojson")
    args = parser.parse_args()

    bbox = {"west": args.west, "south": args.south, "east": args.east, "north": args.north}
    ee = initialize(args.gee_key)
    matrix = dem_matrix(elevation_image(ee), region(ee, bbox), args.scale_m)
    print(f"DEM matrix {matrix.shape[0]}x{matrix.shape[1]}")

    lineaments = extract_lineaments(matrix, bbox, args.min_length_m)
    print(f"lineaments kept: {len(lineaments)}")

    features = []
    for item in lineaments:
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "source": "lineament-dem",
                    "kind": "خط هيكلي محتمل",
                    "length_m": item["length_m"],
                    "bearing_deg": item["bearing_deg"],
                    "confidence": "متوسطة",
                    "note": "مستخرج من التضاريس، وليس فالقًا مرسومًا ميدانيًا.",
                },
                "geometry": {"type": "LineString", "coordinates": item["coords"]},
            }
        )

    gem = clip_gem(bbox, args.gem_cache)
    for feature in gem:
        properties = feature.get("properties") or {}
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "source": "gem-active-fault",
                    "kind": "فالق نشط مرسوم",
                    "name": properties.get("name"),
                    "slip_type": properties.get("slip_type"),
                    "net_slip_rate": properties.get("net_slip_rate"),
                    "confidence": "مرتفعة نسبيًا (مصدر مرسوم)",
                },
                "geometry": feature["geometry"],
            }
        )

    document = {
        "type": "FeatureCollection",
        "bbox": [bbox["west"], bbox["south"], bbox["east"], bbox["north"]],
        "sources": [
            {"source": "lineament-dem", "label": DEM_SOURCE, "count": len(lineaments)},
            {"source": "gem-active-fault", "label": GEM_SOURCE, "count": len(gem)},
        ],
        "caveat": (
            "الخطوط المستخرجة من DEM ليست فوالق مرسومة: هي اتجاهات هيكلية محتملة، "
            "وقد تكون حدود وحدات صخرية أو خطوط تصريف. تُقرأ كدليل ضعيف لا كخريطة جيولوجية."
        ),
        "features": features,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False)
    print(
        json.dumps(
            {
                "path": args.out,
                "bytes": os.path.getsize(args.out),
                "lineaments": len(lineaments),
                "gem_faults": len(gem),
                "median_length_m": sorted(item["length_m"] for item in lineaments)[
                    len(lineaments) // 2
                ]
                if lineaments
                else 0,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
