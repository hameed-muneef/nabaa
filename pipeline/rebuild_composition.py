"""تركيب بديل لسطح الأولوية — **مبني ومقيس ولم يُشحن، ولا يُدمج في السطح**.

السبب مكتوب هنا كي لا يقرأه أحد بعد سنة على أنه تحسين ينتظر مفتاحًا:

1. **وسّع التوزيع:** النصف الأوسط من 4.0 إلى 8.6 نقاط، والقيم المتمايزة من 31 إلى 568.
2. **وأفسد ترتيب الآبار:** متوسط الناجحة صار تحت الجافة بفارق −1.2 (كان 0.0).
3. **والآبار ليست اختبارًا صالحًا أصلًا:** الستة داخل كيلومترين، على **مضلع جيولوجي
   واحد** (القيمة 60 للجميع) و**خلية مطر واحدة** (القيمة 47 للجميع). فلا طبقة في
   المنظومة تفصلها، أيًّا كانت الصيغة. الفارق −1.2 ضجيج لا حكم على التركيب.

فالملف يوثّق تجربة، لا بديلًا. السطح المعروض ما زال التركيب المرجَّح القديم، وبياناته
في `docs/STATE.md`.

"""إعادة تركيب سطح الأولوية: قيود تضرب، وعوامل تُضرب هندسيًا.

العلّة في التركيب السابق أنه متوسط مرجَّح: عامل مؤاتٍ يعوّض عن عامل قاتل، والماء في
موضع يحتاج المصدر والخزان والوصول معًا. فلا يُفيد مطر غزير في وحدة صمّاء على انحدار
40%. فصار:

- الجيولوجيا والانحدار **قيودًا** تضرب الناتج في عامل بين 0.15 و1، لا عوامل تُجمع.
- المطر والغطاء النباتي وارتداد VV **عوامل متصلة** تُجمع بمتوسط هندسي مرجَّح، لأن
  المتوسط الهندسي يحفظ الفروق النسبية ولا يلغيها كما يفعل المتوسط الحسابي.

لا تُعاير الأوزان هنا على الآبار: تسعة أزواج لا تكفي، والمعايرة على هذا العدد تُلائم
ضجيجًا. الأوزان المعلنة اختيار مُعلَن لا نتيجة تدريب، والحاضنة تقول إن كانت تُفرّق.

    python3 pipeline/rebuild_composition.py --package data/packages/... [--write]
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from typing import Iterable

# أوزان العوامل المتصلة: تُعلن هنا وتُكتب في الحزمة، ولا تُخفى في الشيفرة.
CONTINUOUS_WEIGHTS = {
    "rain": 0.35,
    "ndvi": 0.30,
    "vv-db": 0.35,
}

# القيود: أدنى مضاعف وأعلى مضاعف، ونطاق القيمة الذي ينتقل بينهما.
GEOLOGY_FLOOR = 0.15
GEOLOGY_RANGE = (25.0, 85.0)   # ملاءمة الوحدة الصخرية
SLOPE_FLOOR = 0.15
SLOPE_RANGE = (45.0, 95.0)     # الطبقة معكوسة: 100 = شبه منبسط


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def constraint_factor(value: float, floor: float, window: tuple[float, float]) -> float:
    low, high = window
    share = clamp((value - low) / (high - low), 0.0, 1.0)
    return floor + (1.0 - floor) * share


def geometric_mean(values: dict[str, float], weights: dict[str, float]) -> float:
    total = 0.0
    weight_sum = 0.0
    for key, weight in weights.items():
        total += weight * math.log(max(1.0, values[key]))
        weight_sum += weight
    return math.exp(total / weight_sum)


def summarise(name: str, values: list[float]) -> str:
    return (
        f"{name}: min {min(values):.1f} p5 {percentile(values, .05):.1f} "
        f"p25 {percentile(values, .25):.1f} p50 {percentile(values, .5):.1f} "
        f"p75 {percentile(values, .75):.1f} p95 {percentile(values, .95):.1f} "
        f"max {max(values):.1f} distinct {len(set(round(v, 1) for v in values))} "
        f"sd {statistics.pstdev(values):.1f}"
    )


def well_scores(grid: list[float], width: int, height: int, bbox: dict, cell: float,
                wells: Iterable[dict]) -> list[tuple[str, float, int]]:
    out = []
    for well in wells:
        col = int((well["lon"] - bbox["west"]) / cell)
        row = int((bbox["north"] - well["lat"]) / cell)
        if row < 0 or col < 0 or row >= height or col >= width:
            continue
        out.append((well["claimed_outcome"], grid[row * width + col], well["id"]))
    return out


def report_wells(label: str, scores: list[tuple[str, float, int]]) -> None:
    print(f"--- {label}")
    for outcome, value, well_id in sorted(scores, key=lambda item: -item[1]):
        print(f"  well {well_id} {outcome:8s} {value:6.1f}")
    success = [v for o, v, _ in scores if o == "success"]
    dry = [v for o, v, _ in scores if o == "dry"]
    if success and dry:
        print(
            f"  success mean {statistics.mean(success):.1f}  dry mean {statistics.mean(dry):.1f}  "
            f"gap {statistics.mean(success) - statistics.mean(dry):+.1f}  "
            f"all successes above all dry: {min(success) > max(dry)}"
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--wells", default="data/staging.json")
    parser.add_argument("--write", action="store_true", help="اكتب الحزمة بعد إعادة التركيب")
    args = parser.parse_args()

    package = json.load(open(args.package, encoding="utf-8"))
    payload = package["payload"]
    width = payload["grid"]["width"]
    height = payload["grid"]["height"]
    cell = payload["grid"]["cellSizeDeg"]
    bbox = payload["bbox"]
    layers = {layer["key"]: layer for layer in payload["layers"]}
    values = {key: layer["values"] for key, layer in layers.items()}

    old = values["potential"]
    print(summarise("before", old))

    rebuilt: list[float] = []
    factors: list[float] = []
    for index in range(width * height):
        continuous = {key: values[key][index] for key in CONTINUOUS_WEIGHTS}
        geo = constraint_factor(values["geology"][index], GEOLOGY_FLOOR, GEOLOGY_RANGE)
        slope = constraint_factor(values["slope"][index], SLOPE_FLOOR, SLOPE_RANGE)
        factor = geo * slope
        factors.append(factor)
        rebuilt.append(geometric_mean(continuous, CONTINUOUS_WEIGHTS) * factor)

    print(summarise("after ", rebuilt))
    print(f"constraint factor: min {min(factors):.2f} p50 {percentile(factors, .5):.2f} max {max(factors):.2f}")

    wells = json.load(open(args.wells, encoding="utf-8"))["contributions"]
    report_wells("before (wells)", well_scores(old, width, height, bbox, cell, wells))
    report_wells("after  (wells)", well_scores(rebuilt, width, height, bbox, cell, wells))

    if args.write:
        potential = layers["potential"]
        potential["values"] = [int(round(value)) for value in rebuilt]
        weights = []
        for key, weight in CONTINUOUS_WEIGHTS.items():
            weights.append({"key": key, "weight": weight})
        weights.append({"key": "geology", "weight": 0.0})
        weights.append({"key": "slope", "weight": 0.0})
        payload["weights"] = weights
        payload["composition"] = {
            "method": "constraints_times_weighted_geometric_mean",
            "constraints": {
                "geology": {"floor": GEOLOGY_FLOOR, "range": list(GEOLOGY_RANGE)},
                "slope": {"floor": SLOPE_FLOOR, "range": list(SLOPE_RANGE)},
            },
            "continuous": dict(CONTINUOUS_WEIGHTS),
            "note": (
                "الجيولوجيا والانحدار قيود تضرب في الناتج، لا عوامل تُجمع: لا يُعوّض عامل "
                "مؤاتٍ عن وحدة صمّاء أو انحدار شديد. والعوامل المتصلة تُجمع بمتوسط هندسي "
                "مرجَّح كي لا تلغي إحداها الأخرى. الأوزان اختيار معلن لا معايرة: تسعة أزواج "
                "لا تكفي لتدريب، والمعايرة عليها تُلائم ضجيجًا."
            ),
        }
        from nabaa_pipeline.package import build_package, validate_package, write_package

        out = build_package(payload)
        errors = validate_package(out)
        if errors:
            print("validation errors:", errors)
            return 1
        for path in (args.package, args.package.replace("data/packages", "public/packages")):
            write_package(out, path)
        print("checksum", out["checksum"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
