"""معايرة أوزان الطبقات على آبار معروفة النتيجة، بفصل مكاني أثناء الاختبار.

القاعدة الأولى: لا يُعاير شيء بلا آبار. إن لم توجد آبار موثّقة، يخرج التشغيل
بحالة insufficient_wells ولا يخترع أوزانًا ولا مقاييس.

    python3 pipeline/calibrate.py --basin amran_khamir_kharif_banisuraim \
        --wells data/wells/verified-amran.geojson \
        --package data/packages/amran_khamir_kharif_banisuraim.nabaa.json \
        --out data/calibration/amran.json --report docs/reports/amran.md
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
from datetime import datetime, timezone

MIN_WELLS_FOR_CALIBRATION = 20
MIN_WELLS_PER_CLASS = 5
FOLDS = 5


def load_wells(path: str) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    wells = []
    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        geom = feature.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        outcome = props.get("outcome")
        if outcome not in ("success", "dry"):
            continue
        lon, lat = geom["coordinates"][0], geom["coordinates"][1]
        wells.append({"lat": lat, "lon": lon, "outcome": outcome,
                      "verification": props.get("verification")})
    return wells


def cell_of(payload: dict, lat: float, lon: float) -> tuple[int, int] | None:
    bbox, grid = payload["bbox"], payload["grid"]
    if not (bbox["west"] <= lon <= bbox["east"] and bbox["south"] <= lat <= bbox["north"]):
        return None
    col = int((lon - bbox["west"]) / grid["cellSizeDeg"])
    row = int((bbox["north"] - lat) / grid["cellSizeDeg"])
    if row < 0 or col < 0 or row >= grid["height"] or col >= grid["width"]:
        return None
    return row, col


def spatial_folds(wells: list[dict], k: int) -> list[int]:
    """فصل مكاني: تقسيم النافذة إلى شبكة k×k ونسب كل بئر إلى خانتها.

    الفصل المكاني مقصود: بئران متجاوران ليسا دليلين مستقلين.
    """
    lats = [well["lat"] for well in wells]
    lons = [well["lon"] for well in wells]
    lat0, lat1 = min(lats), max(lats)
    lon0, lon1 = min(lons), max(lons)
    lat_span = (lat1 - lat0) or 1e-9
    lon_span = (lon1 - lon0) or 1e-9
    folds = []
    for well in wells:
        row = min(k - 1, int((well["lat"] - lat0) / lat_span * k))
        col = min(k - 1, int((well["lon"] - lon0) / lon_span * k))
        folds.append(row * k + col)
    return folds


def auc(scores: list[float], labels: list[int]) -> float | None:
    """AUC عبر مقارنة كل زوج (نجاح، جاف). يعيد None إن غاب أحد الصنفين."""
    positives = [s for s, y in zip(scores, labels) if y == 1]
    negatives = [s for s, y in zip(scores, labels) if y == 0]
    if not positives or not negatives:
        return None
    wins = 0.0
    for p in positives:
        for n in negatives:
            if p > n:
                wins += 1
            elif p == n:
                wins += 0.5
    return wins / (len(positives) * len(negatives))


# البحث الشبكي ينمو أُسّيًا مع عدد العوامل: 21^7 تركيب لا يُنفَّذ. الحزمة صارت
# تحمل عوامل أكثر مما كان البحث يفترض، فالبحث يُحدّ صراحةً: أعلى العوامل وزنًا
# كما أعلنتها الحزمة، وسقف للتركيبات يُرفض عنده البناء بدل أن يتوقف بلا كلمة.
MAX_FACTORS_IN_SEARCH = 4
MAX_COMBINATIONS = 20_000


def select_search_factors(payload: dict, factor_keys: list[str]) -> list[str]:
    declared = {entry["key"]: entry["weight"] for entry in payload.get("weights") or []}
    ranked = sorted(factor_keys, key=lambda key: -declared.get(key, 0.0))
    return ranked[:MAX_FACTORS_IN_SEARCH]


def weight_grid(factor_keys: list[str], step: float = 0.1):
    """كل تركيبات الأوزان الموجبة التي مجموعها 1، بخطوة معروفة."""
    steps = int(round(1 / step))
    for combo in itertools.product(range(steps + 1), repeat=len(factor_keys)):
        if sum(combo) != steps:
            continue
        yield [c * step for c in combo]



# ---------------------------------------------------------------------------
# مسار الانحدار: عمق الماء تحت السطح مقابل طبقات الحزمة، بفصل مكاني.
#
# التصنيف يسأل «أين ينجح الحفر»، وهذا يحتاج آبارًا بنتيجة معروفة، وهي ناقصة.
# الانحدار يسأل سؤالًا آخر يُجاب عنه اليوم: «كم عمق الماء هنا». المدخلات هي
# الطبقات نفسها التي تحملها الحزمة، فلا شيء يُحسب في مكان لا يستطيع التطبيق رؤيته.
# ---------------------------------------------------------------------------

RIDGE_LAMBDA = 1.0


def load_water_levels(path: str) -> list[dict]:
    """آبار NWRMIS التي تحمل منسوبًا. كلها آبار أنتجت ماءً، وهذا قيد لا يُنسى."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    wells = []
    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        depth = props.get("water_level_m")
        if depth is None:
            continue
        lon, lat = feature["geometry"]["coordinates"][0], feature["geometry"]["coordinates"][1]
        wells.append(
            {
                "lat": lat,
                "lon": lon,
                "depth": float(depth),
                "elevation": props.get("srtm_elevation_m"),
                "district": props.get("district"),
            }
        )
    return wells


def feature_row(payload: dict, lat: float, lon: float, with_elevation: bool,
                elevation: float | None) -> list[float] | None:
    cell = cell_of(payload, lat, lon)
    if cell is None:
        return None
    index = cell[0] * payload["grid"]["width"] + cell[1]
    row = []
    for layer in payload["layers"]:
        if layer["kind"] != "factor":
            continue
        row.append(float(layer["values"][index]))
    if with_elevation:
        if elevation is None:
            return None
        row.append(float(elevation))
    return row


def solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    """حلّ نظام خطي بحذف غاوس مع اختيار العمود الأكبر. صغير (7-8 مجاهيل) وبلا مكتبات."""
    size = len(vector)
    a = [row[:] + [vector[i]] for i, row in enumerate(matrix)]
    for col in range(size):
        pivot = max(range(col, size), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError("المصفوفة غير قابلة للحل: عمود صفري.")
        a[col], a[pivot] = a[pivot], a[col]
        for row in range(col + 1, size):
            factor = a[row][col] / a[col][col]
            if factor == 0:
                continue
            for k in range(col, size + 1):
                a[row][k] -= factor * a[col][k]
    solution = [0.0] * size
    for row in range(size - 1, -1, -1):
        total = a[row][size] - sum(a[row][k] * solution[k] for k in range(row + 1, size))
        solution[row] = total / a[row][row]
    return solution


def ridge_fit(rows: list[list[float]], targets: list[float], lam: float) -> dict:
    """انحدار رِدج: تطبيع من بيانات التدريب وحدها، ثم حلّ مغلق."""
    width = len(rows[0])
    means = [sum(row[j] for row in rows) / len(rows) for j in range(width)]
    sds = []
    for j in range(width):
        variance = sum((row[j] - means[j]) ** 2 for row in rows) / len(rows)
        sds.append(max(variance ** 0.5, 1e-9))
    z = [[(row[j] - means[j]) / sds[j] for j in range(width)] for row in rows]
    mean_y = sum(targets) / len(targets)
    centred = [target - mean_y for target in targets]
    # المجهول الأول هو التقاطع، ثم معاملات المجالات المطبَّعة.
    size = width + 1
    matrix = [[0.0] * size for _ in range(size)]
    vector = [0.0] * size
    for row, target in zip(z, centred):
        extended = [1.0] + row
        for i in range(size):
            vector[i] += extended[i] * target
            for j in range(size):
                matrix[i][j] += extended[i] * extended[j]
    for i in range(1, size):
        matrix[i][i] += lam
    coefs = solve(matrix, vector)
    return {"intercept": mean_y + coefs[0], "coefs": coefs[1:], "means": means, "sds": sds}


def ridge_predict(model: dict, row: list[float]) -> float:
    z = [(row[j] - model["means"][j]) / model["sds"][j] for j in range(len(row))]
    return model["intercept"] + sum(c * value for c, value in zip(model["coefs"], z))


def r2_score(actual: list[float], predicted: list[float]) -> float | None:
    if len(actual) < 2:
        return None
    mean = sum(actual) / len(actual)
    total = sum((value - mean) ** 2 for value in actual)
    if total == 0:
        return None
    residual = sum((value - estimate) ** 2 for value, estimate in zip(actual, predicted))
    return 1 - residual / total


def mae(actual: list[float], predicted: list[float]) -> float | None:
    if not actual:
        return None
    return sum(abs(value - estimate) for value, estimate in zip(actual, predicted)) / len(actual)


def regression_cv(payload: dict, wells: list[dict], with_elevation: bool, k: int = FOLDS,
                  lam: float = RIDGE_LAMBDA) -> dict:
    rows, targets, kept = [], [], []
    for well in wells:
        row = feature_row(payload, well["lat"], well["lon"], with_elevation, well["elevation"])
        if row is None:
            continue
        rows.append(row)
        targets.append(well["depth"])
        kept.append(well)
    label = "الطبقات + الارتفاع" if with_elevation else "الطبقات وحدها"
    if len(rows) < 30:
        return {"features": label, "n": len(rows), "status": "insufficient",
                "note_ar": f"لا انحدار: {len(rows)} بئرًا بمنسوب داخل النافذة، والحد الأدنى 30."}

    folds = spatial_folds(kept, k)
    per_fold = []
    all_actual, all_predicted, baseline_actual, baseline_predicted = [], [], [], []
    for fold in range(k * k):
        train = [i for i, f in enumerate(folds) if f != fold]
        test = [i for i, f in enumerate(folds) if f == fold]
        if len(train) < 30 or len(test) < 5:
            continue
        model = ridge_fit([rows[i] for i in train], [targets[i] for i in train], lam)
        predicted = [ridge_predict(model, rows[i]) for i in test]
        actual = [targets[i] for i in test]
        train_mean = sum(targets[i] for i in train) / len(train)
        per_fold.append(
            {
                "fold": fold,
                "n_train": len(train),
                "n_test": len(test),
                "r2": None if r2_score(actual, predicted) is None else round(r2_score(actual, predicted), 3),
                "mae_m": round(mae(actual, predicted), 1),
                "baseline_mae_m": round(mae(actual, [train_mean] * len(actual)), 1),
            }
        )
        all_actual.extend(actual)
        all_predicted.extend(predicted)
        baseline_actual.extend(actual)
        baseline_predicted.extend([train_mean] * len(actual))

    if not per_fold:
        return {"features": label, "n": len(rows), "status": "no_usable_folds",
                "note_ar": "الفصل المكاني لم ينتج طيّات كافية (كل طيّة تحتاج 5 اختبارات و30 تدريبًا)."}

    r2_values = [fold["r2"] for fold in per_fold if fold["r2"] is not None]
    return {
        "features": label,
        "method": "ridge-regression-depth-to-water",
        "n": len(rows),
        "folds_used": len(per_fold),
        "lambda": lam,
        "r2_mean_spatial_cv": round(sum(r2_values) / len(r2_values), 3) if r2_values else None,
        "r2_pooled": None if r2_score(all_actual, all_predicted) is None else round(r2_score(all_actual, all_predicted), 3),
        "mae_m_pooled": round(mae(all_actual, all_predicted), 1),
        "baseline_mae_m_pooled": round(mae(baseline_actual, baseline_predicted), 1),
        "target": "depth to water below ground surface, metres (NWRMIS 2002-2014)",
        "sample_caveat": (
            "كل سجل في هذه العينة بئر أنتج ماءً: لا بئر جاف واحد، ولا عمق حفر. "
            "فالنموذج يتعلم أين كان الماء في آبار قائمة، لا أين سينجح حفر جديد."
        ),
        "per_fold": per_fold,
        "status": "fitted",
    }



def metres_between(a: dict, b: dict) -> float:
    lat1, lon1, lat2, lon2 = a["lat"], a["lon"], b["lat"], b["lon"]
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return 2 * 6_371_008.8 * math.asin(min(1.0, math.sqrt(h)))


def spatial_interpolation_cv(wells: list[dict], k: int = 4, folds_k: int = FOLDS) -> dict:
    """استيفاء العمق من الآبار المجاورة، بلا أي طبقة: هذه بنية مكانية في السجل نفسه.

    k=4 جيران بوزن 1/د². ونفس الفصل المكاني المستخدم في التصنيف والانحدار.
    """
    if len(wells) < 30:
        return {"status": "insufficient", "n": len(wells)}
    folds = spatial_folds(wells, folds_k)
    actual, predicted, baseline, nearest_predicted = [], [], [], []
    for fold in range(folds_k * folds_k):
        train = [i for i, f in enumerate(folds) if f != fold]
        test = [i for i, f in enumerate(folds) if f == fold]
        if len(train) < 30 or len(test) < 5:
            continue
        train_mean = sum(wells[i]["depth"] for i in train) / len(train)
        for i in test:
            neighbours = sorted((metres_between(wells[i], wells[j]), j) for j in train)[:k]
            weights = [1 / max(distance, 1.0) ** 2 for distance, _ in neighbours]
            predicted.append(
                sum(w * wells[j]["depth"] for w, (_, j) in zip(weights, neighbours)) / sum(weights)
            )
            nearest_predicted.append(wells[neighbours[0][1]]["depth"])
            actual.append(wells[i]["depth"])
            baseline.append(train_mean)
    if not actual:
        return {"status": "no_usable_folds", "n": len(wells)}
    return {
        "method": "inverse-distance-weighted-depth-to-water",
        "neighbours": k,
        "n": len(actual),
        "folds_used": folds_k * folds_k,
        "r2_pooled": None if r2_score(actual, predicted) is None else round(r2_score(actual, predicted), 3),
        "mae_m_pooled": round(mae(actual, predicted), 1),
        "nearest_well_mae_m_pooled": round(mae(actual, nearest_predicted), 1),
        "baseline_mae_m_pooled": round(mae(actual, baseline), 1),
        "target": "depth to water below ground surface, metres (NWRMIS 2002-2014)",
        "sample_caveat": (
            "كل سجل في هذه العينة بئر أنتج ماءً، ولا يحمل عمق حفر. فالخريطة تقول "
            "«كم كان عمق الماء في آبار مجاورة»، لا «كم سيكون في بئر جديد»."
        ),
        "status": "fitted",
    }


def run_depth_regression(package_path: str, water_levels_path: str) -> dict:
    with open(package_path, encoding="utf-8") as handle:
        payload = json.load(handle)["payload"]
    wells = load_water_levels(water_levels_path)
    # نفس العيّنة في المسارين: الآبار التي تقع داخل نافذة الحزمة، فالمقارنة عادلة.
    wells = [well for well in wells if cell_of(payload, well["lat"], well["lon"]) is not None]
    layers_only = regression_cv(payload, wells, with_elevation=False)
    with_elevation = regression_cv(payload, wells, with_elevation=True)
    return {
        "ran_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "wells_with_water_level": len(wells),
        "spatial_interpolation": spatial_interpolation_cv(wells),
        "confidence_effect": "لا شيء: هذا لا يرفع سقف الثقة، ولا يعاير أوزان التصنيف.",
        "package_layers_only": layers_only,
        "with_elevation_diagnostic": with_elevation,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--basin", required=True)
    parser.add_argument("--wells", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--report", default=None)
    parser.add_argument("--water-levels", default=None,
                        help="سجل NWRMIS بمناسيب الماء: يُشغّل مسار الانحدار مع التصنيف")
    args = parser.parse_args()

    ran_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    wells = load_wells(args.wells)
    successes = sum(1 for well in wells if well["outcome"] == "success")
    dry = sum(1 for well in wells if well["outcome"] == "dry")

    result = {
        "basin_id": args.basin,
        "ran_at": ran_at,
        "wells_total": len(wells),
        "wells_success": successes,
        "wells_dry": dry,
        "folds": 0,
        "status": "insufficient_wells",
        "metrics": None,
        "weights": None,
        "confidence_cap": "low",
        "note_ar": "",
    }

    if len(wells) < MIN_WELLS_FOR_CALIBRATION or successes < MIN_WELLS_PER_CLASS or dry < MIN_WELLS_PER_CLASS:
        result["note_ar"] = (
            f"لا معايرة: {len(wells)} بئرًا موثّقًا (نجاح {successes}، جاف {dry}). "
            f"المطلوب {MIN_WELLS_FOR_CALIBRATION} على الأقل، و{MIN_WELLS_PER_CLASS} من كل صنف. "
            "الأوزان تبقى كما وضعها الخبير، والثقة لا تتجاوز «منخفضة»."
        )
    else:
        with open(args.package, encoding="utf-8") as handle:
            package = json.load(handle)
        payload = package["payload"]
        factor_keys = select_search_factors(
            payload, [layer["key"] for layer in payload["layers"] if layer["kind"] == "factor"]
        )
        combinations = 1
        for index in range(len(factor_keys)):
            combinations = combinations * (int(round(1 / 0.1)) + 1) // (index + 1)
        if combinations > MAX_COMBINATIONS:
            raise SystemExit(
                f"البحث عن الأوزان يحتاج {combinations} تركيبة، والحد {MAX_COMBINATIONS}. "
                "قلّل العوامل أو ارفع الخطوة."
            )
        rows = []
        for well in wells:
            cell = cell_of(payload, well["lat"], well["lon"])
            if cell is None:
                continue
            index = cell[0] * payload["grid"]["width"] + cell[1]
            rows.append(
                {
                    "label": 1 if well["outcome"] == "success" else 0,
                    "values": {key: payload["layers"][0]["values"] and next(
                        layer["values"][index] for layer in payload["layers"] if layer["key"] == key
                    ) for key in factor_keys},
                }
            )
        if not rows:
            result["note_ar"] = "لا بئر موثّق داخل نطاق الحزمة، فلا معايرة مكانية ممكنة."
        else:
            folds = spatial_folds([well for well in wells], FOLDS)
            best = None
            for weights in weight_grid(factor_keys):
                fold_scores = []
                for fold in range(FOLDS * FOLDS):
                    train = [row for row, f in zip(rows, folds) if f != fold]
                    test = [row for row, f in zip(rows, folds) if f == fold]
                    if not train or not test:
                        continue
                    scores = [
                        sum(w * row["values"][key] for w, key in zip(weights, factor_keys))
                        for row in test
                    ]
                    fold_scores.append(auc(scores, [row["label"] for row in test]))
                usable = [score for score in fold_scores if score is not None]
                if not usable:
                    continue
                mean_auc = sum(usable) / len(usable)
                if best is None or mean_auc > best[0]:
                    best = (mean_auc, weights, len(usable))
            if best:
                result.update(
                    status="calibrated",
                    searched_factors=factor_keys,
                    folds=best[2],
                    metrics={"auc_mean_spatial_cv": round(best[0], 4),
                             "folds_used": best[2]},
                    weights={key: weight for key, weight in zip(factor_keys, best[1])},
                    confidence_cap="medium",
                    note_ar="معايرة بفصل مكاني؛ النتيجة تصلح لهذه النافذة وحدها.",
                )
            else:
                result["note_ar"] = "الفصل المكاني لم ينتج طيّة صالحة؛ لا أوزان ولا مقاييس."

    if args.water_levels:
        result["depth_regression"] = run_depth_regression(args.package, args.water_levels)

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)

    if args.report:
        template = os.path.join(os.path.dirname(__file__), "..", "docs", "SCIENTIFIC_REPORT_TEMPLATE.md")
        with open(template, encoding="utf-8") as handle:
            body = handle.read()
        filled = (
            body.replace("{{basin_id}}", result["basin_id"])
            .replace("{{ran_at}}", result["ran_at"])
            .replace("{{wells_total}}", str(result["wells_total"]))
            .replace("{{wells_success}}", str(result["wells_success"]))
            .replace("{{wells_dry}}", str(result["wells_dry"]))
            .replace("{{status}}", result["status"])
            .replace("{{cv_metrics}}", json.dumps(result["metrics"], ensure_ascii=False) if result["metrics"] else "لا مقاييس: لم تُنفَّذ معايرة.")
            .replace("{{weights}}", json.dumps(result["weights"], ensure_ascii=False) if result["weights"] else "لا أوزان معايَرة: الأوزان الحالية وضعها الخبير.")
            .replace("{{confidence_cap}}", result["confidence_cap"])
            .replace("{{note_ar}}", result["note_ar"])
        )
        os.makedirs(os.path.dirname(args.report), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as handle:
            handle.write(filled)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
