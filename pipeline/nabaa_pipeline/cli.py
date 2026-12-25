"""سطر أوامر الخط: ينزّل ملف ارتفاع حقيقيًا، يشتق الطبقات، ويكتب حزمة منطقة.

    python -m nabaa_pipeline.cli fetch  --tile N15E044 --out data/dem
    python -m nabaa_pipeline.cli build  --tile N15E044 --out data/packages
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

from .derive import (
    Window,
    local_relief,
    mean_elevation,
    potential_from_terrain,
    slope_degrees,
    terrain_hazard,
)
from .hgt import read_hgt
from .package import PERMIT_NOTICE, build_package, validate_package, write_package

SKADI = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/{band}/{tile}.hgt.gz"
SOURCE_LABEL = (
    "SRTM 1-arc-second عبر AWS Open Data (elevation-tiles-prod/skadi), ملف {tile}.hgt.gz"
)
GAPS_TERRAIN_ONLY = (
    "مشتقة من الارتفاع وحده: لا خريطة جيولوجية رقمية، ولا سجل آبار، ولا قياس هبوط. "
    "لذلك لا تُحسب درجة جدوى ولا ثقة من هذه الطبقة."
)


def fetch_tile(tile: str, out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{tile}.hgt.gz")
    if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
        return path
    url = SKADI.format(band=tile[:3], tile=tile)
    with urllib.request.urlopen(url, timeout=120) as response, open(path, "wb") as handle:
        while True:
            chunk = response.read(1 << 20)
            if not chunk:
                break
            handle.write(chunk)
    return path


def build(tile: str, dem_path: str, out_dir: str, region_id: str, name_ar: str,
          west: float, south: float, east: float, north: float, width: int, height: int) -> dict:
    grid = read_hgt(dem_path, tile=tile)
    win = Window(west=west, south=south, east=east, north=north, width=width, height=height)
    elev = mean_elevation(grid, win)
    slope = slope_degrees(elev, win)
    relief = local_relief(elev, win)
    potential = potential_from_terrain(slope, relief)
    hazard = terrain_hazard(slope)
    built_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    source = SOURCE_LABEL.format(tile=tile)
    today = datetime.now(timezone.utc).date().isoformat()

    payload = {
        "schemaVersion": 1,
        "packageVersion": f"{today}-srtm",
        "regionId": region_id,
        "regionNameAr": name_ar,
        "system": "volcanic-highlands",
        "bbox": {"west": west, "south": south, "east": east, "north": north},
        "grid": {"width": width, "height": height, "cellSizeDeg": win.cell_size_deg},
        "layers": [
            {
                "key": "potential",
                "labelAr": "أولوية الموضع من التضاريس",
                "kind": "potential",
                "source": source,
                "sourceDate": today,
                "gaps": GAPS_TERRAIN_ONLY,
                "values": potential,
            },
            {
                "key": "slope",
                "labelAr": "الانحدار (درجة)",
                "kind": "factor",
                "source": source,
                "sourceDate": today,
                "gaps": "متوسط انحدار الخلية من شبكة 1 ثانية قوسية، لا قياس ميداني.",
                "values": [round(value, 1) for value in slope],
            },
            {
                "key": "relief",
                "labelAr": "الفرق الارتفاعي المحلي (م)",
                "kind": "factor",
                "source": source,
                "sourceDate": today,
                "gaps": "أعلى ناقص أدنى ارتفاع في نافذة 5×5 خلايا حول الخلية.",
                "values": [int(round(value)) for value in relief],
            },
            {
                "key": "terrain-hazard",
                "labelAr": "لا تحفر: انحدار شديد",
                "kind": "mask",
                "source": source,
                "sourceDate": today,
                "gaps": "حجب تضاريسي فقط (انحدار ≥ 20°). لا يمثل هبوطًا أرضيًا ولا خطرًا جيولوجيًا.",
                "values": hazard,
            },
        ],
        "weights": [{"key": "slope", "weight": 0.65}, {"key": "relief", "weight": 0.35}],
        "wellBaseline": {
            "count": 0,
            "source": "لا سجل آبار رقمي متاح لهذه المنطقة بعد",
            "note": "بلا آبار معروفة النتيجة لا معايرة ولا ثقة أعلى من «منخفضة».",
        },
        "calibration": {"calibrated": False, "sampleSize": 0},
        "subsidence": {
            "sourceAr": "لا توجد طبقة هبوط رقمية لهذه المنطقة؛ طبقة الحجب هنا تضاريسية وليست هبوطًا.",
            "periodAr": "—",
            "maxRateCmPerYear": 0,
            "severeThresholdCmPerYear": 2,
        },
        "permitNotice": PERMIT_NOTICE,
        "sample": False,
        "builtAt": built_at,
    }

    package = build_package(payload)
    errors = validate_package(package)
    if errors:
        raise SystemExit("الحزمة لم تجتز التحقق:\n- " + "\n- ".join(errors))

    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{region_id}.nabaa.json")
    checksum = write_package(package, path)
    stats = {
        "regionId": region_id,
        "path": path,
        "checksum": checksum,
        "cells": width * height,
        "elevationM": {"min": round(min(elev)), "max": round(max(elev)),
                       "mean": round(sum(elev) / len(elev))},
        "slopeDeg": {"max": round(max(slope), 1), "mean": round(sum(slope) / len(slope), 1)},
        "potential": {"max": max(potential), "mean": round(sum(potential) / len(potential), 1)},
        "maskCells": {"severe": hazard.count(2), "warning": hazard.count(1)},
        "source": source,
        "sourceDate": today,
    }
    write_index(out_dir, stats, name_ar=name_ar, payload=payload)
    return stats


def write_index(out_dir: str, stats: dict, name_ar: str, payload: dict) -> None:
    """فهرس الحزم: ما يعرضه الـAPI ويقرأه التطبيق، بمصدر كل طبقة وتاريخه."""
    index_path = os.path.join(out_dir, "index.json")
    index = {"schemaVersion": 1, "packages": []}
    if os.path.exists(index_path):
        with open(index_path, encoding="utf-8") as handle:
            index = json.load(handle)
    entry = {
        "regionId": stats["regionId"],
        "regionNameAr": name_ar,
        "system": payload["system"],
        "packageVersion": payload["packageVersion"],
        "file": os.path.basename(stats["path"]),
        "bytes": os.path.getsize(stats["path"]),
        "checksum": stats["checksum"],
        "builtAt": payload["builtAt"],
        "sample": payload["sample"],
        "bbox": payload["bbox"],
        "grid": payload["grid"],
        "layers": [
            {
                "key": layer["key"],
                "labelAr": layer["labelAr"],
                "kind": layer["kind"],
                "source": layer["source"],
                "sourceDate": layer["sourceDate"],
                "gaps": layer.get("gaps"),
            }
            for layer in payload["layers"]
        ],
        "stats": {k: stats[k] for k in ("elevationM", "slopeDeg", "potential", "maskCells")},
    }
    index["packages"] = [p for p in index["packages"] if p["regionId"] != entry["regionId"]]
    index["packages"].append(entry)
    with open(index_path, "w", encoding="utf-8") as handle:
        json.dump(index, handle, ensure_ascii=False, indent=2)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="nabaa-pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    fetch = sub.add_parser("fetch", help="ينزّل ملف ارتفاع SRTM من AWS Open Data")
    fetch.add_argument("--tile", default="N15E044")
    fetch.add_argument("--out", default="data/dem")

    build_cmd = sub.add_parser("build", help="يبني حزمة منطقة من ملف الارتفاع")
    build_cmd.add_argument("--tile", default="N15E044")
    build_cmd.add_argument("--dem", default=None)
    build_cmd.add_argument("--out", default="data/packages")
    build_cmd.add_argument("--region-id", default="ye-highlands-01")
    build_cmd.add_argument("--name-ar", default="مرتفعات صنعاء الغربية — تضاريس حقيقية")
    build_cmd.add_argument("--west", type=float, default=44.10)
    build_cmd.add_argument("--south", type=float, default=15.30)
    build_cmd.add_argument("--east", type=float, default=44.30)
    build_cmd.add_argument("--north", type=float, default=15.50)
    build_cmd.add_argument("--width", type=int, default=200)
    build_cmd.add_argument("--height", type=int, default=200)

    args = parser.parse_args(argv)
    if args.command == "fetch":
        path = fetch_tile(args.tile, args.out)
        print(json.dumps({"tile": args.tile, "path": path,
                          "bytes": os.path.getsize(path)}, ensure_ascii=False))
        return 0

    dem = args.dem or os.path.join("data/dem", f"{args.tile}.hgt.gz")
    if not os.path.exists(dem):
        raise SystemExit(f"ملف الارتفاع غير موجود: {dem}. شغّل fetch أولًا.")
    stats = build(args.tile, dem, args.out, args.region_id, args.name_ar,
                  args.west, args.south, args.east, args.north, args.width, args.height)
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
