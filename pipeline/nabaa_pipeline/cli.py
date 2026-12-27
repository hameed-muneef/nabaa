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
from .geology import GLIM_LEVEL1, load_geojson, rasterize
from .hgt import read_hgt
from .manifest import write_manifest
from .package import (
    PERMIT_NOTICE,
    build_package,
    grid_bbox,
    validate_package,
    write_package,
)

SKADI = "https://s3.amazonaws.com/elevation-tiles-prod/skadi/{band}/{tile}.hgt.gz"
SOURCE_LABEL = (
    "SRTM 1-arc-second عبر AWS Open Data (elevation-tiles-prod/skadi), ملف {tile}.hgt.gz"
)
GLIM_SOURCE = (
    "GLiM v1.0 — Hartmann & Moosdorf (2012), doi:10.1029/2012GC004370؛ "
    "مقياس 1:3,750,000، رخصة CC BY 3.0"
)
GLIM_DATE = "2012-09-12"
GLIM_GAPS = (
    "مقياس 1:3,750,000: المضلع يغطي كيلومترات، وخلية 111 م تأخذ صنف المضلع الذي يقع فيه "
    "مركزها. لا تفصل بين تكوينات متجاورة، ولا تعطي عمقًا ولا سماكة ولا تشققًا مقيسًا."
)
WELLS_SOURCE = "سجلات حفر GWR اليمن (Yemen Borehole Records GIS، خدمة ArcGIS عامة)"
WELLS_NOTE = (
    "سجلات مواقع وليثولوجيا مضيف فقط: لا غلّة ولا منسوب مسجّلين، "
    "فلا تُستخدم لمعايرة الأوزان، والثقة تبقى «منخفضة»."
)
GAPS_TERRAIN_ONLY = (
    "الأولوية = 55% تضاريس + 45% ليثولوجيا GLiM. لا غلّة آبار ولا منسوب مسجّل، "
    "ولا طبقة هبوط رقمية، فالثقة تبقى «منخفضة» ولا تُقرأ كدرجة جدوى."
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
          west: float, south: float, east: float, north: float, width: int, height: int,
          geology_path: str | None = None, wells_path: str | None = None,
          public_dir: str | None = "public/packages",
          built_at: str | None = None,
          package_version: str | None = None) -> dict:
    grid = read_hgt(dem_path, tile=tile)
    # الخلية تُشتق من العرض، والصفوف تُقصّ إلى ما تقسمه الخلية قسمة تامة.
    # الحزمة لا تعلن أرضًا لم تُقرأ: إن بقي كسر صف، يسقط الصف ويُعلن الحد الباقي.
    cell = (east - west) / width
    rows = int((north - south) / cell + 1e-9)
    if rows < 1:
        raise SystemExit(
            f"النافذة أضيق من خلية واحدة: {north - south}° على خلية {cell}°. وسّع النافذة أو صغّر العرض."
        )
    if rows != height:
        print(
            f"تنبيه: الارتفاع المطلوب {height} صفًا لا يقسم النافذة قسمة تامة على خلية "
            f"{cell:.10f}°؛ يُكتب {rows} صفًا ويُعلن الحد المقصوص.",
            file=sys.stderr,
        )
    win = Window(west=west, south=south, east=east, north=south + rows * cell,
                 width=width, height=rows)
    width, height, north = win.width, win.height, win.north
    bbox = grid_bbox(win.west, win.south, win.cell_size_deg, width, height)
    elev = mean_elevation(grid, win)
    slope = slope_degrees(elev, win)
    relief = local_relief(elev, win)
    terrain = potential_from_terrain(slope, relief)
    hazard = terrain_hazard(slope)
    if not geology_path:
        geology_path = os.path.join("data", "geology", f"glim-{region_id}.geojson")
    geo = rasterize(load_geojson(geology_path), west, south, east, north, width, height)
    if not wells_path:
        wells_path = os.path.join("data", "wells", f"gwr-boreholes-{region_id}.geojson")
    well_count = 0
    if wells_path and os.path.exists(wells_path):
        with open(wells_path, encoding="utf-8") as handle:
            well_count = len(json.load(handle).get("features", []))
    # الأولوية = 55% تضاريس + 45% جيولوجيا. القاعدة معلنة هنا وفي docs.
    potential = [int(round(0.55 * t + 0.45 * g)) for t, g in zip(terrain, geo.suitability)]
    # built_at قابل للتثبيت: تشغيلان بنفس المدخلات ونفس built_at يجب أن يعطيا
    # نفس التجزئة، وإلا لم يكن للتحقق من التجزئة معنى بين تشغيلين.
    built_at = built_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    source = SOURCE_LABEL.format(tile=tile)
    today = datetime.now(timezone.utc).date().isoformat()

    payload = {
        "schemaVersion": 1,
        "packageVersion": package_version or f"{today}-srtm",
        "regionId": region_id,
        "regionNameAr": name_ar,
        "system": "volcanic-highlands",
        "bbox": bbox,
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
                "key": "geology",
                "labelAr": "ملاءمة الوحدة الصخرية (GLiM)",
                "kind": "factor",
                "source": GLIM_SOURCE,
                "sourceDate": GLIM_DATE,
                "gaps": GLIM_GAPS,
                "values": geo.suitability,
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
        "weights": [
            {"key": "geology", "weight": 0.45},
            {"key": "slope", "weight": 0.30},
            {"key": "relief", "weight": 0.25},
        ],
        "wellBaseline": {
            "count": well_count,
            "source": WELLS_SOURCE if well_count else "لا سجل آبار رقمي متاح لهذه المنطقة بعد",
            "note": WELLS_NOTE,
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
    # نسخة التطبيق: التطبيق يقرأ من public/packages، فبلا هذه النسخة يبقى على
    # حزمة قديمة بينما الخط يظن أنه بنى جديدة. النسخ جزء من البناء لا خطوة يدوية.
    # المانيفست ناتج بناء لا ملف يُحرَّر: يُولَّد من الحزمة في كل بناء.
    manifest = write_manifest(path)
    stats["manifest"] = {
        "path": manifest.get("region_id"),
        "checksum": manifest["checksum"],
        "bytes": manifest["bytes"],
    }
    if public_dir and os.path.isdir(public_dir):
        import shutil

        shutil.copyfile(path, os.path.join(public_dir, os.path.basename(path)))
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
        "geology": {
            "classes": {GLIM_LEVEL1.get(c, c): n for c, n in geo.counts.items()},
            "dominant": GLIM_LEVEL1.get(geo.dominant, geo.dominant),
            "uncoveredCells": geo.counts.get("nd", 0),
        },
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
    build_cmd.add_argument("--package-version", default=None,
                           help="إصدار الحزمة الصريح، افتراضيًا <التاريخ>-srtm")
    build_cmd.add_argument("--built-at", default=None,
                           help="وقت البناء ISO، لتثبيت التجزئة بين تشغيلين")
    build_cmd.add_argument("--public-dir", default="public/packages",
                           help="نسخة التطبيق من الحزمة، تُنسخ بعد البناء إن وُجد المجلد")
    build_cmd.add_argument("--geology", default=None)
    build_cmd.add_argument("--wells", default=None)

    manifest_cmd = sub.add_parser("manifest", help="يولّد مانيفست الحزمة من الحزمة نفسها")
    manifest_cmd.add_argument("--package", required=True, help="مسار ملف الحزمة")
    manifest_cmd.add_argument("--out", default=None, help="افتراضيًا بجانب الحزمة")
    manifest_cmd.add_argument("--context", default=None, help="ملف السياق المنهجي")

    publish_cmd = sub.add_parser("publish", help="يسجّل حزمة مبنية في سجل PostGIS")
    publish_cmd.add_argument("--package", default=None, help="مسار ملف الحزمة نفسه")
    publish_cmd.add_argument("--out", default="data/packages")
    publish_cmd.add_argument("--region-id", default="ye-highlands-01")
    publish_cmd.add_argument("--database-url", default=None, help="افتراضيًا DATABASE_URL")
    publish_cmd.add_argument(
        "--no-schema",
        action="store_true",
        help="لا تطبّق schema.sql والترحيلات قبل التسجيل",
    )

    args = parser.parse_args(argv)
    if args.command == "fetch":
        path = fetch_tile(args.tile, args.out)
        print(json.dumps({"tile": args.tile, "path": path,
                          "bytes": os.path.getsize(path)}, ensure_ascii=False))
        return 0

    if args.command == "manifest":
        if not os.path.exists(args.package):
            raise SystemExit(f"ملف الحزمة غير موجود: {args.package}")
        manifest = write_manifest(args.package, args.out, args.context)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return 0

    if args.command == "publish":
        from .publish import publish

        path = args.package or os.path.join(args.out, f"{args.region_id}.nabaa.json")
        if not os.path.exists(path):
            raise SystemExit(f"ملف الحزمة غير موجود: {path}. شغّل build أولًا.")
        result = publish(path, args.database_url, apply_schema=not args.no_schema)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    dem = args.dem or os.path.join("data/dem", f"{args.tile}.hgt.gz")
    if not os.path.exists(dem):
        raise SystemExit(f"ملف الارتفاع غير موجود: {dem}. شغّل fetch أولًا.")
    stats = build(args.tile, dem, args.out, args.region_id, args.name_ar,
                  args.west, args.south, args.east, args.north, args.width, args.height,
                  getattr(args, "geology", None), getattr(args, "wells", None),
                  getattr(args, "public_dir", "public/packages"),
                  getattr(args, "built_at", None),
                  getattr(args, "package_version", None))
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
