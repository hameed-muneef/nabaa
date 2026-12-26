"""يبني حزمة حوض عمران التجريبي: خمر، خارف، بني صريم.

كل طبقة هنا محسوبة من مصدر حقيقي مذكور باسمه وتاريخه، وما لا يمكن بناؤه بصدق
لا يُكتب في الحزمة ولا في المانيفست. يعيد أيضًا manifest.json بالعقد الكامل.

    python3 -m nabaa_pipeline.build_pilot --gee-key /path/to/key.json
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone

from .derive import Window, local_relief, terrain_hazard
from .gee_layers import (
    WINDOW_END,
    WINDOW_START,
    chirps_total_image,
    elevation_image,
    initialize,
    ndvi_image,
    region,
    sample_cells,
    sentinel1_vv_image,
    slope_image,
)
from .geology import GLIM_LEVEL1, load_geojson, rasterize
from .insar import load_triptych, sample_to_cells, severity_grid, summarise
from .package import PERMIT_NOTICE, build_package, validate_package, write_package
from .structure import load_structure, proximity_grid

REGION_ID = "amran_khamir_kharif_banisuraim"
NAME_AR = "حوض عمران: خمر، خارف، بني صريم"
BBOX = {"west": 43.70, "south": 15.65, "east": 44.10, "north": 16.15}

# تنبيه: الشبكة هنا 233×232 خلية على خلية واحدة، فارتفاع الشبكة 232.75 خلية.
# أي أن الحزمة تعلن 125 مترًا جنوب آخر صف فعلي. الحارس في package.py يرفض هذه
# الحزمة اليوم، وهذا مقصود: القرار بين قصّ الحد الجنوبي إلى 15.651123596 أو
# إضافة الصف 233 لصاحب المشروع، لا لهذا الملف. لا يُعاد بناء حزمة عمران قبل ذلك.
CELL_DEG = 0.0015
SCALE_M = 170

# أوزان يضعها الخبير، لا معايرة: تُعلن كذلك في المانيفست وفي فجوات كل طبقة.
WEIGHTS = [
    {"key": "geology", "weight": 0.25},
    {"key": "structure", "weight": 0.15},
    {"key": "ndvi", "weight": 0.15},
    {"key": "vv-db", "weight": 0.10},
    {"key": "rain", "weight": 0.10},
    {"key": "slope", "weight": 0.15},
    {"key": "relief", "weight": 0.10},
]

INSAR_SOURCE = (
    "Sentinel-1 InSAR، path 6 frame 539 هابط، 88 زوجًا من 89 تاريخًا 2024-01-23 إلى 2026-12-09، "
    "معالجة ASF HyP3 (INSAR_ISCE_MULTI_BURST، ISCE2 2.6.5)، تجميع 640 م"
)
INSAR_PERIOD = "2024-01-23 إلى 2026-12-09"
INSAR_GAPS = (
    "الإشارة: موجب = بعيدًا عن القمر = هبوط، وسالب = اقتراب، ولم تُقلب. "
    "خط نظر واحد (هابط فقط)، فالسرعة تخلط الرأسية بالأفقية؛ التحويل إلى رأسية (÷cos 32.4°) إرشادي. "
    "أُزيل ميل مستوٍ لكل زوج، فالهبوط الإقليمي الواسع مستبعد بالبناء، وما يبقى حركة محلية بمقياس المستوطنة. "
    "السيغما تفترض ضوضاء بيضاء، والأرقام تُقرأ «نحو 4 مم/سنة» لا بمنازل عشرية. "
    "الخلايا التي تغطيتها < 0.95 لا تُقرأ أصلًا، ولا تصنع منطقة حمراء."
)
STRUCTURE_SOURCE = (
    "خطوط مستخرجة آليًا من SRTM (Canny + Hough احتمالي، تصفية بطول ≥ 2 كم)، "
    "مدمجة مع GEM Global Active Faults (CC BY-SA)"
)
STRUCTURE_GAPS = (
    "«فوالق محتملة وخطوط هيكلية»، لا فوالق مرسومة: قد تكون حدود وحدات صخرية أو خطوط تصريف. "
    "GEM النشطة لا تحوي أي فالق داخل هذه النافذة، فكل ما هنا مستخرج من التضاريس."
)


def normalise(values: list[float | None]) -> tuple[list[int], float, float]:
    """تطبيع إلى 0-100 داخل النافذة، مع إعلان الحدين اللذين طُبِّع عليهما."""
    present = [v for v in values if v is not None]
    if not present:
        raise SystemExit("طبقة بلا أي قيمة: لا تُكتب في الحزمة.")
    low, high = min(present), max(present)
    span = (high - low) or 1.0
    return [int(round(100 * ((v if v is not None else low) - low) / span)) for v in values], low, high


def fill_missing(values: list[float | None], width: int, height: int) -> list[float]:
    """يملأ الخلايا الفارغة بمتوسط جيرانها الموجودين، ويعلن العدد في المانيفست."""
    filled = list(values)
    for index, value in enumerate(filled):
        if value is not None:
            continue
        row, col = divmod(index, width)
        neighbours = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                r, c = row + dr, col + dc
                if 0 <= r < height and 0 <= c < width:
                    candidate = filled[r * width + c]
                    if candidate is not None:
                        neighbours.append(candidate)
        filled[index] = sum(neighbours) / len(neighbours) if neighbours else 0.0
    return [float(v) for v in filled]


def _context_block() -> dict:
    """بيانات إقليمية متاحة لكنها لا تدخل الترتيب، وتُعلن كذلك صراحة."""
    path = os.path.join("data", "context", "amran-gravity.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        gravity = json.load(handle)
    return {
        "gravity": {
            "dataset": gravity.get("dataset"),
            "citation": gravity.get("citation"),
            "resolution_m": gravity.get("resolution_m"),
            "raw_field_mGal": gravity.get("raw_field_mGal"),
            "status": gravity.get("status"),
            "role": gravity.get("role"),
            "reduction": gravity.get("reduction"),
        }
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gee-key", default=None)
    parser.add_argument("--out", default="data/packages")
    args = parser.parse_args()

    width = int(round((BBOX["east"] - BBOX["west"]) / CELL_DEG))
    height = int(round((BBOX["north"] - BBOX["south"]) / CELL_DEG))
    window = Window(width=width, height=height, **BBOX)
    today = datetime.now(timezone.utc).date().isoformat()
    built_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    ee = initialize(args.gee_key)
    geom = region(ee, BBOX)

    raw: dict[str, list[float | None]] = {}
    missing: dict[str, int] = {}
    for key, image in (
        ("elevation", elevation_image(ee)),
        ("slope", slope_image(ee)),
        ("ndvi", ndvi_image(ee, geom)),
        ("vv-db", sentinel1_vv_image(ee, geom)),
        ("rain", chirps_total_image(ee, geom)),
    ):
        values, gaps = sample_cells(image, geom, BBOX, width, height, SCALE_M)
        raw[key] = values
        missing[key] = gaps
        print(f"{key}: {width * height - gaps} خلية بقيمة، {gaps} فارغة")

    elevation = fill_missing(raw["elevation"], width, height)
    slope = fill_missing(raw["slope"], width, height)
    relief = local_relief(elevation, window)

    layers = []
    normalised_stats = {}

    def add_layer(key, label, kind, values, source, source_date, resolution_m, gaps_text):
        layers.append(
            {
                "key": key,
                "labelAr": label,
                "kind": kind,
                "source": source,
                "sourceDate": source_date,
                "resolution_m": resolution_m,
                "gaps": gaps_text,
                "values": values,
            }
        )

    slope_real_lo = min(slope)
    slope_real_hi = max(slope)
    slope_norm, _, _ = normalise([-v for v in slope])
    relief_norm, relief_lo, relief_hi = normalise(relief)
    ndvi_norm, ndvi_lo, ndvi_hi = normalise(raw["ndvi"])
    vv_norm, vv_lo, vv_hi = normalise(raw["vv-db"])
    rain_norm, rain_lo, rain_hi = normalise(raw["rain"])

    for key, bounds in (
        ("slope", (slope_real_lo, slope_real_hi)),
        ("relief", (relief_lo, relief_hi)),
        ("ndvi", (ndvi_lo, ndvi_hi)),
        ("vv-db", (vv_lo, vv_hi)),
        ("rain", (rain_lo, rain_hi)),
    ):
        normalised_stats[key] = {"min": bounds[0], "max": bounds[1]}

    add_layer(
        "slope",
        "الانحدار (معكوس ومطبَّع: الأقل انحدارًا أعلى)",
        "factor",
        slope_norm,
        "SRTM 1-arc-second (USGS/SRTMGL1_003) عبر Earth Engine، ثم اشتقاق الانحدار",
        today,
        "30 م مصدر، 170 م خلية",
        f"انحدار من {slope_real_lo:.1f}° إلى {slope_real_hi:.1f}°، ومعكوس عند الترجيح (الأقل انحدارًا أعلى)؛ لا قياس ميداني.",
    )
    add_layer(
        "relief",
        "الفرق الارتفاعي المحلي (مطبَّع)",
        "factor",
        relief_norm,
        "SRTM 1-arc-second (USGS/SRTMGL1_003) عبر Earth Engine",
        today,
        "30 م مصدر، 170 م خلية",
        f"أعلى ناقص أدنى ارتفاع في نافذة 5×5 خلايا؛ طُبِّع بين {relief_lo:.0f} و{relief_hi:.0f} م.",
    )
    add_layer(
        "ndvi",
        "الغطاء النباتي NDVI (مطبَّع)",
        "factor",
        ndvi_norm,
        f"Sentinel-2 SR Harmonized (COPERNICUS/S2_SR_HARMONIZED)، وسيط {WINDOW_START} إلى {WINDOW_END}، سحب < 20%",
        today,
        "10 م مصدر، 170 م خلية",
        f"وسيط سنة واحدة؛ طُبِّع بين {ndvi_lo:.3f} و{ndvi_hi:.3f}. الغطاء النباتي مؤشر غير مباشر للرطوبة، لا قياسًا لها.",
    )
    add_layer(
        "vv-db",
        "رطوبة السطح من رادار Sentinel-1 (مطبَّعة)",
        "factor",
        vv_norm,
        f"Sentinel-1 GRD IW VV (COPERNICUS/S1_GRD)، متوسط {WINDOW_START} إلى {WINDOW_END}",
        today,
        "10 م مصدر، 170 م خلية",
        f"VV بالديسيبل، متوسط سنة؛ طُبِّع بين {vv_lo:.2f} و{vv_hi:.2f} dB. خشونة السطح وتغيّر الزاوية يؤثران، وهو مؤشر نسبي لا رطوبة تربة مقيسة.",
    )
    add_layer(
        "rain",
        "الأمطار التراكمية (مطبَّعة)",
        "factor",
        rain_norm,
        f"CHIRPS Daily (UCSB-CHG/CHIRPS/DAILY)، مجموع {WINDOW_START} إلى {WINDOW_END}",
        today,
        "5566 م (0.05°)",
        f"مجموع سنة كاملة؛ طُبِّع بين {rain_lo:.0f} و{rain_hi:.0f} مم. دقة 0.05° تعني خلية واحدة تغطي مساحة الحزمة تقريبًا، فهي سياق مناخي لا اختلافًا مكانيًا.",
    )

    geology_path = os.path.join("data", "geology", f"glim-{REGION_ID}.geojson")
    geo = rasterize(load_geojson(geology_path), BBOX["west"], BBOX["south"], BBOX["east"], BBOX["north"], width, height)
    add_layer(
        "geology",
        "ملاءمة الوحدة الصخرية (GLiM)",
        "factor",
        geo.suitability,
        "GLiM v1.0 — Hartmann & Moosdorf (2012), doi:10.1029/2012GC004370، رخصة CC BY 3.0",
        "2012-09-12",
        "1:3,750,000 (كيلومترات لكل مضلع)",
        "مقياس 1:3,750,000: الخلية تأخذ صنف المضلع الذي يقع فيه مركزها؛ لا عمق ولا سماكة ولا تشقق مقيس.",
    )
    structure_path = os.path.join("data", "structure", f"amran-structure.geojson")
    segments = load_structure(structure_path)
    add_layer(
        "structure",
        "القرب من فوالق محتملة وخطوط هيكلية",
        "factor",
        proximity_grid(segments, BBOX, width, height),
        STRUCTURE_SOURCE,
        today,
        "خطوط من DEM 120 م (طول وسيط ~3 كم)",
        STRUCTURE_GAPS,
    )
    rate, sigma, coverage = load_triptych(
        os.path.join("data", "insar", "subsidence_los_rate_mm_yr.tif"),
        os.path.join("data", "insar", "subsidence_los_rate_sigma_mm_yr.tif"),
        os.path.join("data", "insar", "subsidence_coverage_fraction.tif"),
    )
    insar_grid = severity_grid(rate, sigma, coverage)
    insar_severity, insar_rates = sample_to_cells(insar_grid, BBOX, width, height, rate)
    insar_stats = summarise(rate, sigma, coverage, insar_grid)
    add_layer(
        "subsidence",
        "لا تحفر: هبوط أرضي مقيس بـInSAR",
        "mask",
        insar_severity,
        INSAR_SOURCE,
        "2026-12-09",
        "640 م مصدر، 167 م خلية",
        INSAR_GAPS,
    )
    add_layer(
        "terrain-hazard",
        "لا تحفر: انحدار شديد",
        "mask",
        terrain_hazard(slope),
        "SRTM 1-arc-second عبر Earth Engine (اشتقاق انحدار)",
        today,
        "30 م مصدر، 170 م خلية",
        "حجب تضاريسي فقط (انحدار ≥ 20°). لا توجد طبقة هبوط InSAR لهذه النافذة، فالخطر الجيولوجي غير ممثَّل.",
    )

    potential = []
    for index in range(width * height):
        total = 0.0
        for entry in WEIGHTS:
            layer = next(item for item in layers if item["key"] == entry["key"])
            total += entry["weight"] * layer["values"][index]
        potential.append(int(round(total)))

    layers.insert(
        0,
        {
            "key": "potential",
            "labelAr": "أولوية الموضع (تركيب مرجَّح، غير معاير)",
            "kind": "potential",
            "source": "تركيب من الطبقات أعلاه بأوزان يضعها الخبير",
            "sourceDate": today,
            "resolution_m": "170 م",
            "gaps": "الأوزان غير معايرة على آبار معروفة النتيجة، فالثقة تبقى «منخفضة».",
            "values": potential,
        },
    )

    wells_path = os.path.join("data", "wells", f"gwr-boreholes-{REGION_ID}.geojson")
    well_count = 0
    if os.path.exists(wells_path):
        with open(wells_path, encoding="utf-8") as handle:
            well_count = len(json.load(handle).get("features", []))

    payload = {
        "schemaVersion": 1,
        "packageVersion": f"{today}-pilot",
        "regionId": REGION_ID,
        "regionNameAr": NAME_AR,
        "system": "volcanic-highlands",
        "bbox": BBOX,
        "grid": {"width": width, "height": height, "cellSizeDeg": window.cell_size_deg},
        "layers": layers,
        "weights": WEIGHTS,
        "wellBaseline": {
            "count": well_count,
            "source": "لا سجل آبار داخل نافذة عمران: خدمة GWR لا تحوي أي سجل شمال 15.88°",
            "note": "بلا آبار معروفة النتيجة لا معايرة ولا ثقة أعلى من «منخفضة»، والمحرك يرفض إعطاء درجة.",
        },
        "calibration": {"calibrated": False, "sampleSize": 0},
        "subsidence": {
            "sourceAr": (
                "Sentinel-1 InSAR، مسار 6 إطار 539 هابط، معالجة ASF HyP3 — "
                "سرعة على خط النظر، موجب = هبوط"
            ),
            "periodAr": INSAR_PERIOD,
            "maxRateCmPerYear": round(
                max((item["los_rate_mm_yr"] for item in insar_stats["cores"].values()), default=0) / 10,
                2,
            ),
            "severeThresholdCmPerYear": 0.8,
        },
        "permitNotice": PERMIT_NOTICE,
        "sample": False,
        "builtAt": built_at,
    }

    package = build_package(payload)
    errors = validate_package(package)
    if errors:
        raise SystemExit("الحزمة لم تجتز التحقق:\n- " + "\n- ".join(errors))

    os.makedirs(args.out, exist_ok=True)
    path = os.path.join(args.out, f"{REGION_ID}.nabaa.json")
    checksum = write_package(package, path)

    manifest = {
        "region_id": REGION_ID,
        "region_name_ar": NAME_AR,
        "schema_version": 1,
        "package_version": payload["packageVersion"],
        "built_at": built_at,
        "checksum": checksum,
        "bytes": os.path.getsize(path),
        "bbox": BBOX,
        "grid": payload["grid"],
        "districts": ["خمر", "خارف", "بني صريم"],
        "calibration_status": "insufficient_wells",
        "cv_metrics": None,
        "confidence_cap": "low",
        "wells": {
            "total": well_count,
            "verified": 0,
            "note": "لا سجل آبار داخل النافذة؛ لا معايرة ممكنة اليوم.",
        },
        "time_window": {"start": WINDOW_START, "end": WINDOW_END},
        "layers": [
            {
                "key": layer["key"],
                "label_ar": layer["labelAr"],
                "kind": layer["kind"],
                "source": layer["source"],
                "data_freshness_date": layer["sourceDate"],
                "resolution_m": layer["resolution_m"],
                "gaps": layer["gaps"],
                "normalised": normalised_stats.get(layer["key"]),
                "empty_cells_filled": missing.get(layer["key"], 0),
            }
            for layer in layers
        ],
        "structure": {
            "lineaments": len(segments),
            "gem_active_faults_in_window": sum(1 for seg in segments if seg["source"] == "gem-active-fault"),
            "source": STRUCTURE_SOURCE,
            "caveat": STRUCTURE_GAPS,
        },
        "insar": {
            "source": INSAR_SOURCE,
            "period": INSAR_PERIOD,
            "pairs": 88,
            "geometry": "path 6، frame 539، هابط، burst 006_011721_IW1 و006_011720_IW1",
            "grid": "EPSG:32638، 640 م، 163×91",
            "sign": "موجب = بعيدًا عن القمر = هبوط",
            "rule": {
                "min_coverage": 0.95,
                "sigma_multiple": 3.0,
                "warning_rate_mm_yr": 4.0,
                "severe_rate_mm_yr": 8.0,
                "neighbour_rule": "6 من 8 للتحذير، 7 من 8 للحجب",
            },
            "stats": insar_stats,
            "statements": {
                "Kharif": "سرعة هبوط على خط النظر +4.0 ± 0.5 مم/سنة (8.6 سيغما)، 2024-01-23 إلى 2026-12-09، هابط؛ رأسية إرشادية ~4.8 مم/سنة.",
                "Khamir": "لا حركة تُكتشف فوق أرضية الضوضاء، نحو ±3 مم/سنة — ليست سرعة.",
                "Bani Suraim": "لا حركة تُكتشف فوق أرضية الضوضاء، نحو ±3 مم/سنة — ليست سرعة.",
            },
            "caveats": [
                "أُزيل ميل مستوٍ لكل زوج، فالهبوط الإقليمي الواسع مستبعد بالبناء.",
                "هندسة واحدة هابطة: خط النظر يخلط الرأسية والأفقية.",
                "السيغما تفترض ضوضاء بيضاء؛ التضخيم للارتباط الزمني يُبقي خريف فوق 2 سيغما.",
                "بقع ±10 مم/سنة بعيدًا عن النوى غلاف جوي وبقايا فكّ طور، وليست خطرًا.",
            ],
            "credit": "Contains modified Copernicus Sentinel data 2024-2026, processed by ESA; InSAR products processed by ASF DAAC HyP3.",
            "manifest_files": ["data/insar/subsidence_manifest.json", "data/insar/subsidence_manifest.md"],
        },
        "context": _context_block(),
        "not_built": [
            {
                "key": "subsidence",
                "reason": "لا طبقة هبوط InSAR لهذه النافذة؛ طبقة الحجب تضاريسية فقط.",
            },
            {
                "key": "wells",
                "reason": "خدمة GWR العامة لا تحوي أي سجل حفر داخل نافذة عمران (أقصى شمال 15.88°).",
            },
            {
                "key": "mapped-faults",
                "reason": (
                    "GEM Global Active Faults لا تحوي أي فالق داخل النافذة (تحقق من الملف الكامل: "
                    "صفر تقاطع). الموجود طبقة «فوالق محتملة وخطوط هيكلية» مستخرجة من DEM، "
                    "وليست فوالق مرسومة."
                ),
            },
        ],
    }
    manifest_path = os.path.join(args.out, f"{REGION_ID}.manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)

    print(
        json.dumps(
            {
                "region": REGION_ID,
                "path": path,
                "manifest": manifest_path,
                "bytes": manifest["bytes"],
                "checksum": checksum,
                "cells": width * height,
                "layers": [layer["key"] for layer in layers],
                "wells": well_count,
                "missing_pixels": missing,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
