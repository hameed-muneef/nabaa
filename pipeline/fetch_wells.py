"""ينزّل سجلات الحفر اليمنية (GWR) لمنطقة الحزمة ويحفظها GeoJSON في المستودع.

المصدر خدمة ArcGIS عامة: YEM Borehole Records GIS، ضمن خريطة "Yemen Water Point
Information" المنشورة على arcgis.com. التنزيل يحتاج الشبكة، والبناء لا يحتاجها.

    python3 pipeline/fetch_wells.py --out data/wells/gwr-boreholes-ye-highlands-01.geojson
"""

from __future__ import annotations

import argparse
import json
import os
import urllib.parse
import urllib.request

SERVICE = (
    "https://services2.arcgis.com/gmEC1e2ecZnyynki/arcgis/rest/services/"
    "YEM_Norehole_Records_GIS/FeatureServer/0/query"
)
SOURCE = (
    "سجلات حفر GWR اليمن — Yemen Borehole Records GIS، خدمة ArcGIS عامة "
    "(خدمة المياه الجوفية، اليمن)"
)
NOTE = (
    "سجلات مواقع وليثولوجيا مضيف فقط: لا تحوي غلّة ولا منسوبًا مسجّلين، "
    "فلا تُستخدم لمعايرة الأوزان، والثقة تبقى «منخفضة»."
)
FIELDS = (
    "Longitude,Latitude,Unique_Code__,Type_of_Data,Year_of_Data,"
    "Name_of_Area_Region_Basin,Well_Name_Number__Feature_Name_,"
    "Dam_Aquifer_Name_Host_Lithology,Drilling_Date,Source_Report_Title"
)


def fetch(west: float, south: float, east: float, north: float) -> list[dict]:
    query = urllib.parse.urlencode(
        {
            "where": "1=1",
            "geometry": f"{west},{south},{east},{north}",
            "geometryType": "esriGeometryEnvelope",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "outFields": FIELDS,
            "returnGeometry": "false",
            "resultRecordCount": "2000",
            "f": "json",
        }
    )
    with urllib.request.urlopen(f"{SERVICE}?{query}", timeout=60) as response:
        payload = json.load(response)
    return [feature.get("attributes", {}) for feature in payload.get("features", [])]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--west", type=float, default=44.10)
    parser.add_argument("--south", type=float, default=15.30)
    parser.add_argument("--east", type=float, default=44.30)
    parser.add_argument("--north", type=float, default=15.50)
    parser.add_argument("--out", default="data/wells/gwr-boreholes-ye-highlands-01.geojson")
    args = parser.parse_args()

    records = fetch(args.west, args.south, args.east, args.north)
    features = []
    for record in records:
        lon, lat = record.get("Longitude"), record.get("Latitude")
        if lon is None or lat is None:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {key: value for key, value in record.items() if key not in ("Longitude", "Latitude")},
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
            }
        )
    document = {
        "type": "FeatureCollection",
        "source": SOURCE,
        "note": NOTE,
        "fetchedOn": "2026-12-25",
        "bbox": [args.west, args.south, args.east, args.north],
        "features": features,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False)
    print(
        json.dumps(
            {
                "path": args.out,
                "count": len(features),
                "bytes": os.path.getsize(args.out),
                "withLithology": sum(
                    1 for f in features if f["properties"].get("Drilling_Date")
                ),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
