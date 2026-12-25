"""يضيف طبقة الآبار المرجعية (NWRMIS) إلى حزمة قائمة، ويعيد حساب التجزئة.

الطبقة مرجعية للعرض فقط: «أقرب بئر معروف ومنسوبه»، ولا تدخل في الدرجة ولا في المعايرة.
كل سجل فيها بئر أنتج ماءً، فلا يوجد فيها فشل واحد، ولو عُوير بها لأُعلِّم النموذج أن
كل مكان ينجح. الحقل `notCalibration` صريح كي لا يقرأها كود لاحق كأنها معايرة.

    python3 pipeline/add_wells_reference.py \
        --package data/packages/amran_khamir_kharif_banisuraim.nabaa.json \
        --wells data/wells/nwrmis-amran.geojson
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from nabaa_pipeline.package import build_package, validate_package, write_package  # noqa: E402

SOURCE = (
    "Yemen NWRMIS national groundwater database (water-quality and water-level records), "
    "published as Groundwater Relief feature service YEM_NWRMIS_WQ"
)
GAPS = (
    "طبقة مرجعية للعرض فقط، وليست معايرة: كل سجل فيها بئر أنتج ماءً، ولا يوجد فيها بئر جاف "
    "واحد، فمن يعاير بها يعلّم النموذج أن كل مكان ينجح. ولا يحمل أي سجل فيها عمق حفر ولا "
    "حالة بئر: الحالة «غير معروفة» في كل الصفوف. الإحداثيات بلا طريقة مسح معلنة، فليست "
    "قياس GPS عند رأس البئر. القيم قديمة: 2002-2014، ومعظمها 2005-2009. المنسوب عمق تحت "
    "سطح الأرض بالمتر، والملوحة توصيل كهربائي EC بميكروسيمنز/سم كما يعطيها المصدر، لا TDS. "
    "والثقة في أي نتيجة في هذه الحزمة تبقى «منخفضة»: هذه الطبقة لا ترفعها."
)


def build_section(geojson_path: str, bbox: dict) -> dict:
    with open(geojson_path, encoding="utf-8") as handle:
        data = json.load(handle)
    points = []
    outside = 0
    with_level = 0
    for feature in data["features"]:
        lon, lat = feature["geometry"]["coordinates"][0], feature["geometry"]["coordinates"][1]
        if not (bbox["west"] <= lon <= bbox["east"] and bbox["south"] <= lat <= bbox["north"]):
            outside += 1
            continue
        props = feature["properties"]
        if props.get("water_level_m") is not None:
            with_level += 1
        points.append(
            {
                "wellId": props["well_id"],
                "district": props["district"],
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "waterLevelM": props.get("water_level_m"),
                "ecUScm": props.get("ec_us_cm"),
            }
        )
    return {
        "count": len(points),
        "withWaterLevel": with_level,
        "recordsOutsideWindow": outside,
        "source": data.get("source", SOURCE),
        "sourceUrl": data.get("source_url"),
        "sourceDate": "2002-2014",
        "coordinateType": "unknown",
        "wellStatus": "unknown",
        "fields": ["wellId", "district", "lat", "lon", "waterLevelM", "ecUScm"],
        "gaps": GAPS,
        "notCalibration": True,
        "points": points,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--wells", required=True)
    parser.add_argument("--also-public", default=None, help="نسخة عامة تُكتب بنفس المحتوى")
    args = parser.parse_args()

    with open(args.package, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    section = build_section(args.wells, payload["bbox"])
    payload["wellsReference"] = section

    rebuilt = build_package(payload)
    errors = validate_package(rebuilt)
    if errors:
        raise SystemExit("الحزمة لم تجتز التحقق:\n- " + "\n- ".join(errors))
    checksum = write_package(rebuilt, args.package)
    if args.also_public:
        write_package(rebuilt, args.also_public)
    print(json.dumps({"count": section["count"], "withWaterLevel": section["withWaterLevel"],
                      "recordsOutsideWindow": section["recordsOutsideWindow"],
                      "checksum": checksum,
                      "bytes": os.path.getsize(args.package)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
