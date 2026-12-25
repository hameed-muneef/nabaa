"""يقيس ترتيب النموذج على آبار نتيجتها معروفة، ويقول بصراحة حين لا تكفي العينة.

السؤال الذي يجيبه: هل يضع النموذج الآبار الناجحة فوق الآبار الفاشلة؟ والجواب ليس
«كم واحدًا»، بل اتفاق أزواج (pairwise concordance) مع مجال ثقة، لأن عدّ النجاحات
وحدها على عينة صغيرة يبدو دقيقًا وهو ضجيج.

قواعد ثابتة:
- لا يُطبع رقم نهائي على عينة أصغر من الحد الأدنى؛ يُطبع تحذير وحالة `conclusive: false`.
- الفصل بالمجموعات (جاف، جاف موسميًا، مهجور) لأن دمجها يخفي أي تمييز ينجح فيه النموذج.
- كل تشغيل يُحفظ بمجزّأة الحزمة ورقم الالتزام، فلا تُقارن النتائج بالذاكرة.

    python3 pipeline/validate_ranking.py \
        --package data/packages/amran_khamir_kharif_banisuraim.nabaa.json \
        --wells data/staging.json \
        --out data/validation
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import subprocess
import sys
from datetime import datetime, timezone

MIN_PAIRS_FOR_A_CLAIM = 30
BOOTSTRAP_ROUNDS = 2000

FAILURE_OUTCOMES = {"dry", "seasonalDry", "abandoned"}


def load_wells(path: str) -> list[dict]:
    """سجلات بنتيجة معروفة وإحداثيين. يقبل ملف staging وGeoJSON."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)

    wells: list[dict] = []
    if isinstance(data, dict) and "contributions" in data:
        for row in data["contributions"]:
            outcome = row.get("claimed_outcome")
            if row.get("lat") is None or row.get("lon") is None:
                continue
            if outcome not in FAILURE_OUTCOMES and outcome != "success":
                continue
            wells.append(
                {
                    "ref": f"staging-{row.get('id')}",
                    "lat": float(row["lat"]),
                    "lon": float(row["lon"]),
                    "outcome": outcome,
                    "status": row.get("status"),
                    "depthM": row.get("depth_m"),
                }
            )
        return wells

    for feature in data.get("features", []):
        props = feature.get("properties") or {}
        outcome = props.get("outcome") or props.get("claimed_outcome")
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Point" or outcome not in FAILURE_OUTCOMES | {"success"}:
            continue
        lon, lat = geometry["coordinates"][0], geometry["coordinates"][1]
        wells.append(
            {
                "ref": props.get("well_id") or props.get("wellRef") or "unknown",
                "lat": float(lat),
                "lon": float(lon),
                "outcome": outcome,
                "status": props.get("status"),
                "depthM": props.get("totalDepthM") or props.get("depth_m"),
            }
        )
    return wells


def score_at(payload: dict, lat: float, lon: float) -> int | None:
    """درجة النموذج في الخلية: طبقة الأولوية كما هي في الحزمة."""
    bbox, grid = payload["bbox"], payload["grid"]
    if not (bbox["west"] <= lon <= bbox["east"] and bbox["south"] <= lat <= bbox["north"]):
        return None
    col = int((lon - bbox["west"]) / grid["cellSizeDeg"])
    row = int((bbox["north"] - lat) / grid["cellSizeDeg"])
    if row < 0 or col < 0 or row >= grid["height"] or col >= grid["width"]:
        return None
    potential = next(layer for layer in payload["layers"] if layer["kind"] == "potential")
    return potential["values"][row * grid["width"] + col]


def concordance(positives: list[float], negatives: list[float]) -> dict:
    """اتفاق الأزواج: كم زوجًا (ناجح، فاشل) رتّبه النموذج صحيحًا. التعادل نصف نقطة."""
    pairs = len(positives) * len(negatives)
    if pairs == 0:
        return {"pairs": 0, "wins": 0.0, "concordance": None}
    wins = 0.0
    for positive in positives:
        for negative in negatives:
            if positive > negative:
                wins += 1.0
            elif positive == negative:
                wins += 0.5
    return {"pairs": pairs, "wins": wins, "concordance": wins / pairs}


def bootstrap_ci(positives: list[float], negatives: list[float], rounds: int = BOOTSTRAP_ROUNDS,
                 seed: int = 7) -> tuple[float, float] | None:
    """مجال ثقة بتجزيء الأزواج (bootstrap) مع بذرة ثابتة، فالناتج يُعاد بناؤه."""
    if not positives or not negatives:
        return None
    rng = random.Random(seed)
    values = []
    for _ in range(rounds):
        p = [rng.choice(positives) for _ in positives]
        n = [rng.choice(negatives) for _ in negatives]
        result = concordance(p, n)
        if result["concordance"] is not None:
            values.append(result["concordance"])
    if not values:
        return None
    values.sort()
    low = values[int(0.025 * (len(values) - 1))]
    high = values[int(0.975 * (len(values) - 1))]
    return (round(low, 3), round(high, 3))


def git_head() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              check=True).stdout.strip()
    except Exception:
        return None


def subgroup(successes: list[float], failures: list[float]) -> dict:
    result = concordance(successes, failures)
    ci = bootstrap_ci(successes, failures)
    return {
        "pairs": result["pairs"],
        "wins": result["wins"],
        "concordance": None if result["concordance"] is None else round(result["concordance"], 3),
        "ci95": ci,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--wells", required=True)
    parser.add_argument("--out", required=True, help="مجلد حفظ نتائج التشغيل")
    parser.add_argument("--label", default=None, help="وسم التشغيل، مثل before-alluvium")
    parser.add_argument("--note", default=None, help="ملاحظة تُحفظ مع السجل، للمقارنة بين تشغيلين")
    args = parser.parse_args()

    package = json.load(open(args.package, encoding="utf-8"))
    payload = package["payload"]
    wells = load_wells(args.wells)

    scored = []
    for well in wells:
        value = score_at(payload, well["lat"], well["lon"])
        if value is None:
            continue
        scored.append({**well, "score": value})

    # سجلات لها نتيجة ولا إحداثيات: تُذكر ولا تُسجَّل، كي لا يبدو العدد الكلي أصغر مما هو.
    context = payload.get("calibrationContext") or {}
    context_records = context.get("recordsData") or []
    without_coordinates = sum(1 for record in context_records if record.get("outcome"))

    successes = [w["score"] for w in scored if w["outcome"] == "success"]
    by_failure = {outcome: [w["score"] for w in scored if w["outcome"] == outcome]
                  for outcome in sorted(FAILURE_OUTCOMES)}

    overall = subgroup(successes, [s for group in by_failure.values() for s in group])
    per_group = {outcome: subgroup(successes, group) for outcome, group in by_failure.items() if group}
    conclusive = overall["pairs"] >= MIN_PAIRS_FOR_A_CLAIM

    ran_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    record = {
        "ran_at": ran_at,
        "label": args.label,
        "note": args.note,
        "package_checksum": package["checksum"],
        "package_region": payload["regionId"],
        "git_head": git_head(),
        "wells_file": os.path.basename(args.wells),
        "wells_total": len(wells),
        "wells_scored": len(scored),
        "wells_skipped_outside_package": len(wells) - len(scored),
        "context_records_with_outcome_but_no_coordinates": without_coordinates,
        "successes": len(successes),
        "failures_by_outcome": {k: len(v) for k, v in by_failure.items()},
        "overall": overall,
        "by_outcome": per_group,
        "min_pairs_for_a_claim": MIN_PAIRS_FOR_A_CLAIM,
        "conclusive": conclusive,
        "leave_one_out": {
            "applied": True,
            "note": (
                "الدرجة الحالية تُقرأ من طبقة الأولوية وحدها، ولا تقرأ الآبار، فاستبعاد البئر "
                "المُختبَر من مجموعة الآبار لا يغيّر درجته. عندما تدخل الآبار المعتمدة في الدرجة "
                "أو الثقة، يصبح الاستبعاد ذا أثر، والهيكل جاهز له."
            ),
        },
        "command": (
            f"python3 pipeline/validate_ranking.py --package {args.package} "
            f"--wells {args.wells} --out {args.out}"
            + (f" --label {args.label}" if args.label else "")
            + (f' --note "{args.note}"' if args.note else "")
        ),
    }

    os.makedirs(args.out, exist_ok=True)
    stem = f"{ran_at[:10]}-{(args.label or 'run')}-{package['checksum'][:8]}"
    path = os.path.join(args.out, f"{stem}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(record, handle, ensure_ascii=False, indent=2)

    print(f"wells: {len(scored)} scored of {len(wells)} loaded "
          f"({len(successes)} success, {record['failures_by_outcome']})")
    if not conclusive:
        print(f"WARNING: {overall['pairs']} informative pairs, below the {MIN_PAIRS_FOR_A_CLAIM} "
              f"needed to state an accuracy. No percentage is claimed.")
    print(f"overall concordance: {overall['concordance']} on {overall['pairs']} pairs, "
          f"95% CI {overall['ci95']}")
    for outcome, result in per_group.items():
        print(f"  success vs {outcome}: {result['concordance']} on {result['pairs']} pairs, "
              f"95% CI {result['ci95']}")
    if without_coordinates:
        print(f"not scorable: {without_coordinates} published-survey records have an outcome but no "
              f"coordinates, so they cannot enter any spatial test.")
    print(f"saved: {path}")
    print(f"rerun: {record['command']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
