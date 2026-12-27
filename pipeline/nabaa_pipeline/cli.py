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
from .hgt import mosaic, read_hgt
from .manifest import write_manifest
from .rock import load_class_grid, load_mapping, resample_nearest, unknown_codes
from .score import (
    MAX_NODATA_SHARE,
    check_coverage,
    load_csv_grid,
    read_sidecar,
    resample_to_grid,
)
from .wells import (
    RESOLVED_STATUSES,
    build_block,
    read_depth_by_id,
    read_depth_classes,
    read_register,
    select,
)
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


def _load_dem(dem_path: str | None, tile: str, win) -> object:
    """يحمّل ملف الارتفاع، أو يلحم كل ملف يغطي النافذة.

    النافذة التي تعبر خط طول كاملًا تحتاج ملفين؛ وقراءة ملف واحد ثم قصّ نافذة
    تمتد خارجه تعطي أعمدة من المكان الخطأ بلا تنبيه.
    """
    if dem_path and os.path.exists(dem_path):
        return read_hgt(dem_path, tile=tile)
    tiles = []
    for lon in range(int(win.west // 1), int(win.east // 1) + 1):
        name = f"{tile[:3]}E{lon:03d}"
        path = os.path.join("data", "dem", f"{name}.hgt.gz")
        if not os.path.exists(path):
            raise SystemExit(f"ملف ارتفاع مفقود للنافذة: {path}. شغّل fetch أولًا.")
        tiles.append(read_hgt(path, tile=name))
    return mosaic(tiles) if len(tiles) > 1 else tiles[0]


def build(tile: str, dem_path: str, out_dir: str, region_id: str, name_ar: str,
          west: float, south: float, east: float, north: float, width: int, height: int,
          geology_path: str | None = None, wells_path: str | None = None,
          public_dir: str | None = "public/packages",
          built_at: str | None = None,
          package_version: str | None = None,
          wells_csv: str | None = None,
          wells_source: str = "",
          wells_source_date: str = "",
          wells_depth_csv: str | None = None,
          wells_depth_by_id: str | None = None,
          score_csv: str | None = None,
          score_raster: str | None = None,
          score_instrument: str = "",
          score_resampling: str = "bilinear",
          score_cuts: list[float] | None = None,
          score_sidecar: str | None = None,
          score_caveat: str = "",
          rock_csv: str | None = None,
          rock_mapping: str | None = None,
          score_source: str = "",
          score_date: str = "",
          score_kind: str = "six-factor-refit",
          score_factors: list[str] | None = None,
          score_weights: dict[str, float] | None = None,
          score_note: str = "") -> dict:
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
    elev = mean_elevation(_load_dem(dem_path, tile, win), win)
    slope = slope_degrees(elev, win)
    relief = local_relief(elev, win)
    terrain = potential_from_terrain(slope, relief)
    hazard = terrain_hazard(slope)
    if not geology_path:
        geology_path = os.path.join("data", "geology", f"glim-{region_id}.geojson")
    geo = None
    if os.path.exists(geology_path):
        geo = rasterize(load_geojson(geology_path), west, south, east, north, width, height)
    elif not score_csv and not score_raster:
        raise SystemExit(
            f"ملف جيولوجيا المنطقة غير موجود: {geology_path}. بلا سطح من النموذج لا طبقة ملاءمة، "
            "ولا تُبنى حزمة نصفها مفقود."
        )
    else:
        print(
            f"تنبيه: لا قصّ GLiM لهذه المنطقة ({geology_path})؛ الصخر يدخل عبر سطح النموذج "
            "ولا طبقة ملاءمة منفصلة.",
            file=sys.stderr,
        )
    if not wells_path:
        wells_path = os.path.join("data", "wells", f"gwr-boreholes-{region_id}.geojson")
    well_count = 0
    if wells_path and os.path.exists(wells_path):
        with open(wells_path, encoding="utf-8") as handle:
            well_count = len(json.load(handle).get("features", []))
    # الأولوية = 55% تضاريس + 45% جيولوجيا. القاعدة معلنة هنا وفي docs.
    potential = (
        [int(round(0.55 * t + 0.45 * g)) for t, g in zip(terrain, geo.suitability)]
        if geo is not None else []
    )

    # built_at قابل للتثبيت: تشغيلان بنفس المدخلات ونفس built_at يجب أن يعطيا
    # نفس التجزئة، وإلا لم يكن للتحقق من التجزئة معنى بين تشغيلين.
    built_at = built_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    source = SOURCE_LABEL.format(tile=tile)
    today = datetime.now(timezone.utc).date().isoformat()

    # سطح الدرجة من النموذج يحل محل الاشتقاق التضاريسي كاملًا. لا يُخلط الاثنان:
    # خليطٌ في حزمة واحدة يجعل البطاقة تصف ستة عوامل في بعض الخلايا وتضاريس في غيرها.
    score_block: dict | None = None
    if score_csv or score_raster:
        if not score_instrument:
            raise SystemExit(
                "سطح الدرجة يحتاج أداته: --score-instrument (refit_logistic أو hand_weighted_index). "
                "لا قيمة افتراضية: أداتان مختلفتان لا تُكتبان بالاسم نفسه."
            )
        if not score_factors or not score_weights:
            raise SystemExit(
                "سطح الدرجة يحتاج عوامله وأوزانه: --score-factors و--score-weights. "
                "سطح بلا مصدر معلن لا يُقبل، ولو كان ملفه سليمًا."
            )
        if not score_csv:
            raise SystemExit("سطح الدرجة يُقرأ من --score-csv؛ تسليم الراستر يحتاج تحويلًا أولًا.")
        grid = load_csv_grid(score_csv)
        values, report = resample_to_grid(
            grid, win.west, win.south, win.east, win.north, width, height
        )
        problems = check_coverage(report)
        if report["nativeResolutionDeg"] < win.cell_size_deg * (1 - 1e-9):
            problems.append(
                f"دقة السطح الأصلية {report['nativeResolutionDeg']}° أدق من خلية الحزمة "
                f"{win.cell_size_deg:.6f}°: طبقة تدّعي دقة لا تحملها الشبكة."
            )
        if problems:
            raise SystemExit("سطح الدرجة لم يجتز التحقق:\n- " + "\n- ".join(problems))
        potential = [int(round(value)) for value in values]
        sidecar = read_sidecar(score_sidecar) if score_sidecar else {}
        cuts = score_cuts or sidecar.get("rank_tercile_cuts") or []
        if len(cuts) != 2:
            raise SystemExit(
                "قطعا الرتبة (rankCuts) غير معلنين. يُؤخذان من مانيفست النموذج، "
                "لا من توزيع الاحتمال."
            )
        standardisation = sidecar.get("scoreStandardisation") or {}
        score_block = {
            "instrument": score_instrument,
            "provenance": {
                "kind": "six-factor-refit",
                "factors": list(score_factors),
                "weights": dict(score_weights),
                "intercept": float(sidecar.get("intercept", 0.0)) if sidecar else None,
                "standardisation": standardisation,
                "note": "سطح من النموذج على شبكة الحزمة، لا اشتقاق تضاريسي.",
            },
            "values": {
                "unit": "rank-index-0-100",
                "higherIsBetter": True,
                "notProbability": True,
            },
            "coverage": {
                "cells": report["cells"],
                "missingCells": report["missingCells"],
                "missingShare": report["missingShare"],
                "nativeResolutionDeg": report["nativeResolutionDeg"],
                "sourceGrid": report["sourceGrid"],
                "resampling": score_resampling,
                "crs": "EPSG:4326",
            },
            "rankCuts": [float(cuts[0]), float(cuts[1])],
            "caveat": score_caveat or sidecar.get("scoreCaveat") or (
                "الدرجة مدخل ترتيب: ليست معايرة ولا تُطبع كنسبة. المعرّف ليس مقيسًا: "
                "حدود المناخ مستوفاة من 2.5 دقيقة قوسية."
            ),
            "source": score_source or "نموذج الأولوية (تسليم راستر على شبكة الحزمة)",
            "sourceDate": score_date or today,
        }
        if not standardisation:
            raise SystemExit(
                "مانيفست النموذج لا يحمل تعيير المدخلات (scoreStandardisation): متوسط وانحراف كل عامل. "
                "بلا هما لا تُعاد بناء الدرجة، فلا تُشحن."
            )
        if sidecar.get("scoreInstrument") and sidecar["scoreInstrument"] != score_instrument:
            raise SystemExit(
                f"الأداة المعلنة {score_instrument!r} تخالف أداة مانيفست النموذج "
                f"{sidecar['scoreInstrument']!r}."
            )
        print(
            f"سطح الدرجة: {report['cells']} خلية، {report['missingCells']} بلا قيمة "
            f"({report['missingShare'] * 100:.2f}%، الحد {MAX_NODATA_SHARE * 100:.0f}%)، "
            f"دقته الأصلية {report['nativeResolutionDeg']}° على خلية {win.cell_size_deg:.6f}°",
            file=sys.stderr,
        )

    wells_block: dict | None = None
    if wells_csv:
        if not wells_source or not wells_source_date:
            raise SystemExit(
                "كتلة الآبار تحتاج مصدرها وتاريخه: --wells-source و--wells-source-date. "
                "نقطة بلا مصدر ليست نتيجة موثّقة."
            )
        rows = read_register(wells_csv)
        depth_by_coord = read_depth_classes(wells_depth_csv) if wells_depth_csv else None
        depth_by_id = read_depth_by_id(wells_depth_by_id) if wells_depth_by_id else None
        points, selection = select(
            rows, bbox, depth_by_coord=depth_by_coord, depth_by_id=depth_by_id
        )
        wells_block = build_block(
            points,
            source=wells_source,
            source_date=wells_source_date,
            bbox=bbox,
            rows_in_source_file=len(rows),
            resolved_statuses=RESOLVED_STATUSES,
            selection=selection,
            depth_source=(
                "wec_map: فئة العمق كما سجّلتها خريطة WEC 2004، من عمود v1.2.0 نفسه"
                if wells_depth_by_id
                else "سجل قديم مربوط بالإحداثيات إلى أربع منازل"
                if wells_depth_csv
                else "لا تبويب عمق متاح لهذه المنطقة"
            ),
        )
        if score_block is not None:
            coverage = score_block["coverage"]
            wells_block["gaps"] += (
                f" سطح الدرجة: {coverage['missingCells']} خلية من {coverage['cells']} "
                f"({coverage['missingShare'] * 100:.2f}%) بلا قيمة داخل الحدود، "
                f"والحد المسموح {MAX_NODATA_SHARE * 100:.0f}%."
            )
        well_count = wells_block["resolvedCount"]
        print(
            f"الآبار: {wells_block['count']} نقطة من {len(rows)} سجلًا، "
            f"واستُبعد {selection.get('outside', 0)} خارج الحدود، "
            f"{selection.get('badType', 0)} بنوع غير معروف، و"
            f"{selection.get('withDepth', 0)} نقطة بتبويب عمق.",
            file=sys.stderr,
        )

    layers: list[dict] = [
        {
            "key": "potential",
            "labelAr": (
                "أولوية الموضع من النموذج (ستة عوامل)"
                if score_block else "أولوية الموضع من التضاريس"
            ),
            "kind": "potential",
            "source": score_block["source"] if score_block else source,
            "sourceDate": score_block["sourceDate"] if score_block else today,
            "gaps": (
                "درجة النموذج على شبكة الحزمة: "
                + " + ".join(
                    f"{key} {weight:g}"
                    for key, weight in score_block["provenance"]["weights"].items()
                )
                + f". {score_block['provenance']['note']}"
                if score_block else GAPS_TERRAIN_ONLY
            ),
            "nativeResolutionDeg": (
                score_block["coverage"]["nativeResolutionDeg"] if score_block else win.cell_size_deg
            ),
            "values": potential,
        },
    ]
    if geo is not None:
        layers.append(
            {
                "key": "geology",
                "labelAr": "ملاءمة الوحدة الصخرية (GLiM)",
                "kind": "factor",
                "source": GLIM_SOURCE,
                "sourceDate": GLIM_DATE,
                "gaps": GLIM_GAPS,
                "nativeResolutionDeg": win.cell_size_deg,
                "values": geo.suitability,
            }
        )
    layers.extend(
        [
            {
                "key": "elevation",
                "labelAr": "الارتفاع (م فوق سطح البحر)",
                "kind": "factor",
                "source": source,
                "sourceDate": today,
                "gaps": (
                    "متوسط ارتفاع الخلية من شبكة 1 ثانية قوسية. ارتفاع لا منسوب ماء: "
                    "لا يقول شيئًا عن عمق الماء ولا عن الطبقة الحاملة."
                ),
                "nativeResolutionDeg": win.cell_size_deg,
                "values": [int(round(value)) for value in elev],
            },
            {
                "key": "slope",
                "labelAr": "الانحدار (درجة)",
                "kind": "factor",
                "source": source,
                "sourceDate": today,
                "gaps": "متوسط انحدار الخلية من شبكة 1 ثانية قوسية، لا قياس ميداني.",
                "nativeResolutionDeg": win.cell_size_deg,
                "values": [round(value, 1) for value in slope],
            },
            {
                "key": "relief",
                "labelAr": "الفرق الارتفاعي المحلي (م)",
                "kind": "factor",
                "source": source,
                "sourceDate": today,
                "gaps": "أعلى ناقص أدنى ارتفاع في نافذة 5×5 خلايا حول الخلية.",
                "nativeResolutionDeg": win.cell_size_deg,
                "values": [int(round(value)) for value in relief],
            },
            {
                "key": "terrain-hazard",
                "labelAr": "لا تحفر: انحدار شديد",
                "kind": "mask",
                "source": source,
                "sourceDate": today,
                "gaps": "حجب تضاريسي فقط (انحدار ≥ 20°). لا يمثل هبوطًا أرضيًا ولا خطرًا جيولوجيًا.",
                "nativeResolutionDeg": win.cell_size_deg,
                "values": hazard,
            },
        ]
    )

    payload = {
        "schemaVersion": 1,
        "packageVersion": package_version or f"{today}-srtm",
        "regionId": region_id,
        "regionNameAr": name_ar,
        "system": "volcanic-highlands",
        "bbox": bbox,
        "grid": {"width": width, "height": height, "cellSizeDeg": win.cell_size_deg},
        "layers": layers,
        # جدول أوزان واحد لكل حزمة. حزمة سطحها من النموذج لا تحمل أوزانًا أرضية
        # بجانب معاملات النموذج: رقمان يقولان كيف تُصنع الدرجة، فأحدهما كاذب.
        "weights": (
            []
            if score_block
            else [
                {"key": "geology", "weight": 0.45},
                {"key": "slope", "weight": 0.30},
                {"key": "relief", "weight": 0.25},
            ]
        ),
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

    rock_layer: dict | None = None
    rock_classes: dict | None = None
    if rock_csv:
        if not rock_mapping:
            raise SystemExit("طبقة الصنف الصخري تحتاج تربيطها: --rock-mapping.")
        mapping = load_mapping(rock_mapping)
        rock_grid = load_class_grid(rock_csv)
        rock_values, rock_report = resample_nearest(
            rock_grid, win.west, win.south, win.east, win.north, width, height
        )
        stray = unknown_codes(rock_values, mapping)
        if stray:
            raise SystemExit(
                f"طبقة الصنف الصخري فيها رموز خارج التربيط: {stray}. لا تُشحن."
            )
        if rock_report["outsideCells"]:
            print(
                f"تنبيه: {rock_report['outsideCells']} خلية حزمة خارج شبكة الأصناف "
                f"({rock_report['outsideShare'] * 100:.3f}%)، أولها {rock_report['outsideExamples'][:3]}",
                file=sys.stderr,
            )
        used = sorted({value for value in rock_values})
        rock_classes = {
            str(code): {
                "class": mapping["code_to_class"][str(code)],
                "nameAr": mapping["class_names_ar"][mapping["code_to_class"][str(code)]],
                "nameEn": (mapping.get("class_names_en") or {}).get(
                    mapping["code_to_class"][str(code)], ""
                ),
            }
            for code in used
        }
        rock_layer = {
            "key": "rock-class",
            "labelAr": "المجموعة الصخرية (GLiM)",
            "kind": "factor",
            "classKind": "lithological-group",
            "source": mapping.get("source", "GLiM v1.0"),
            "sourceDate": "2012-09-12",
            "gaps": (
                "مجموعة صخرية عريضة لا تكوين مسمّى: GLiM بمقياس 1:3,750,000 يقول "
                "«صخور رسوبية كربوناتية» ولا يقول «حجر عمران الجيري». "
                f"الرمز {rock_values and 'من'} التسليم على شبكة 0.005°، "
                "معاين بأقرب جار على شبكة الحزمة."
            ),
            "nativeResolutionDeg": rock_report["nativeResolutionDeg"],
            "values": rock_values,
        }
        # طبقة الملاءمة الجيولوجية تُشتق من الأصناف نفسها: لكل صنف درجة ملاءمة
        # معلنة في التربيط. بلا هذه الطبقة يرفض المحرك إعطاء درجة لأي نقطة في
        # المنطقة («الخريطة الجيولوجية غير متاحة»)، وهي المعلومة نفسها التي كانت
        # تحملها طبقة geology في الحزم الأخرى.
        scores = mapping.get("suitability_score") or {}
        missing_scores = [
            code for code in used if mapping["code_to_class"][str(code)] not in scores
        ]
        if missing_scores:
            raise SystemExit(
                f"أصناف بلا درجة ملاءمة في التربيط: {missing_scores}. لا تُخمَّن درجة."
            )
        geology_values = [
            int(round(100 * scores[mapping["code_to_class"][str(code)]])) for code in rock_values
        ]
        geology_layer = {
            "key": "geology",
            "labelAr": "ملاءمة الوحدة الصخرية (GLiM)",
            "kind": "factor",
            "source": mapping.get("source", "GLiM v1.0")
            + "؛ درجات الملاءمة لكل صنف منقولة عن تربيط التسليم",
            "sourceDate": "2012-09-12",
            "gaps": (
                "ملاءمة مجموعة صخرية لا خصائص تكوين: GLiM بمقياس 1:3,750,000 يعطي "
                "مجموعات عريضة، ودرجة كل مجموعة (رواسب غير متماسكة 1.0، بازلت 0.4، "
                "متحولة 0.1) اختيار منهجي لا قياس غلّة. الطبقة مشتقة من أصناف "
                "rock-class نفسها، ومقياسها 0.005°."
            ),
            "nativeResolutionDeg": rock_report["nativeResolutionDeg"],
            "values": geology_values,
        }
        print(
            f"صنف الصخر: {len(used)} صنفًا، {rock_report['cells']} خلية، "
            f"خارج الشبكة {rock_report['outsideCells']}؛ وملاءمة جيولوجية مشتقة منه",
            file=sys.stderr,
        )

    if rock_layer is not None:
        layers.insert(1, rock_layer)
        layers.insert(2, geology_layer)
    if rock_classes is not None:
        payload["rockClasses"] = rock_classes
    if score_block is not None:
        payload["score"] = score_block
    if wells_block is not None:
        payload["wells"] = wells_block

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
        "geology": (
            {
                "classes": {GLIM_LEVEL1.get(c, c): n for c, n in geo.counts.items()},
                "dominant": GLIM_LEVEL1.get(geo.dominant, geo.dominant),
                "uncoveredCells": geo.counts.get("nd", 0),
            }
            if geo is not None
            else {"classes": {}, "dominant": None, "uncoveredCells": None,
                  "note": "لا قصّ GLiM لهذه المنطقة؛ الصخر يدخل عبر سطح النموذج."}
        ),
        "source": source,
        "sourceDate": today,
    }
    # المانيفست ناتج بناء لا ملف يُحرَّر: يُولَّد من الحزمة بعد كتابتها.
    manifest = write_manifest(path)
    stats["manifest"] = {
        "path": manifest.get("region_id"),
        "checksum": manifest["checksum"],
        "bytes": manifest["bytes"],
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


def parse_factors(text: str) -> list[str]:
    return [item.strip() for item in text.split(",") if item.strip()]


def parse_floats(text: str) -> list[float]:
    return [float(item) for item in text.split(",") if item.strip()]


def parse_weights(text: str) -> dict[str, float]:
    """أوزان النموذج كما أرسلها: ``slope=0.2,relief=0.25``.

    تُكتب في الحزمة كما هي؛ لا تُعاد تسويتها إلى واحد هنا، فالحارس هو من يرفض
    مجموعة لا تجمع إلى واحد بدل أن يخفي الخطأ بمعايرة صامتة.
    """
    weights: dict[str, float] = {}
    for item in text.split(","):
        if not item.strip():
            continue
        if "=" not in item:
            raise SystemExit(f"وزن غير مفهوم: {item!r}. الصيغة factor=0.25.")
        key, value = item.split("=", 1)
        weights[key.strip()] = float(value)
    return weights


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
    build_cmd.add_argument("--wells-csv", default=None, help="سجل الآبار (CSV) الذي تُبنى منه الكتلة")
    build_cmd.add_argument("--wells-source", default="", help="اسم مصدر السجل كما يُكتب في الحزمة")
    build_cmd.add_argument("--wells-source-date", default="", help="تاريخ إصدار السجل YYYY-MM-DD")
    build_cmd.add_argument("--wells-depth-csv", default=None,
                           help="سجل قديم يحمل تبويب العمق، يُربط بالإحداثيات")
    build_cmd.add_argument("--wells-depth-by-id", default=None,
                           help="عمود depth_class من v1.2.0، يُربط بالمعرّف")
    build_cmd.add_argument("--score-csv", default=None, help="تسليم CSV لسطح الدرجة (رأس يحمل الشبكة والوحدة)")
    build_cmd.add_argument("--score-raster", default=None, help="GeoTIFF سطح الدرجة (يُحوّل إلى CSV أولًا)")
    build_cmd.add_argument("--score-instrument", default="", help="refit_logistic أو hand_weighted_index؛ بلا افتراضي")
    build_cmd.add_argument("--score-resampling", default="bilinear")
    build_cmd.add_argument("--score-cuts", default="", help="قطعا الرتبة مثل 33.3333,66.6667")
    build_cmd.add_argument("--score-sidecar", default=None, help="مانيفست النموذج الجانبي")
    build_cmd.add_argument("--score-caveat", default="")
    build_cmd.add_argument("--rock-csv", default=None, help="شبكة أصناف GLiM المسلَّمة (CSV)")
    build_cmd.add_argument("--rock-mapping", default=None, help="ملف تربيط الرمز بالصنف")
    build_cmd.add_argument("--score-source", default="")
    build_cmd.add_argument("--score-date", default="")
    build_cmd.add_argument("--score-kind", default="six-factor-refit",
                           choices=("six-factor-refit", "fewer-inputs", "terrain-derived"))
    build_cmd.add_argument("--score-factors", default="", help="أسماء العوامل مفصولة بفواصل")
    build_cmd.add_argument("--score-weights", default="", help="أوزان مثل slope=0.2,relief=0.25")
    build_cmd.add_argument("--score-note", default="")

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

    dem = args.dem
    stats = build(args.tile, dem, args.out, args.region_id, args.name_ar,
                  args.west, args.south, args.east, args.north, args.width, args.height,
                  getattr(args, "geology", None), getattr(args, "wells", None),
                  getattr(args, "public_dir", "public/packages"),
                  getattr(args, "built_at", None),
                  getattr(args, "package_version", None),
                  getattr(args, "wells_csv", None),
                  getattr(args, "wells_source", ""),
                  getattr(args, "wells_source_date", ""),
                  getattr(args, "wells_depth_csv", None),
                  getattr(args, "wells_depth_by_id", None),
                  getattr(args, "score_csv", None),
                  getattr(args, "score_raster", None),
                  getattr(args, "score_instrument", ""),
                  getattr(args, "score_resampling", "bilinear"),
                  parse_floats(getattr(args, "score_cuts", "")),
                  getattr(args, "score_sidecar", None),
                  getattr(args, "score_caveat", ""),
                  getattr(args, "rock_csv", None),
                  getattr(args, "rock_mapping", None),
                  getattr(args, "score_source", ""),
                  getattr(args, "score_date", ""),
                  getattr(args, "score_kind", "six-factor-refit"),
                  parse_factors(getattr(args, "score_factors", "")),
                  parse_weights(getattr(args, "score_weights", "")),
                  getattr(args, "score_note", ""))
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
