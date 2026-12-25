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


def weight_grid(factor_keys: list[str], step: float = 0.1):
    """كل تركيبات الأوزان الموجبة التي مجموعها 1، بخطوة معروفة."""
    steps = int(round(1 / step))
    for combo in itertools.product(range(steps + 1), repeat=len(factor_keys)):
        if sum(combo) != steps:
            continue
        yield [c * step for c in combo]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--basin", required=True)
    parser.add_argument("--wells", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--report", default=None)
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
        factor_keys = [layer["key"] for layer in payload["layers"] if layer["kind"] == "factor"]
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
                    folds=best[2],
                    metrics={"auc_mean_spatial_cv": round(best[0], 4),
                             "folds_used": best[2]},
                    weights={key: weight for key, weight in zip(factor_keys, best[1])},
                    confidence_cap="medium",
                    note_ar="معايرة بفصل مكاني؛ النتيجة تصلح لهذه النافذة وحدها.",
                )
            else:
                result["note_ar"] = "الفصل المكاني لم ينتج طيّة صالحة؛ لا أوزان ولا مقاييس."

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
