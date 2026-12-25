"""يعيد توزيع أوزان الحزمة ويعيد بناء طبقة الأولوية، مع تسجيل سبب التغيير.

الأوزان ليست معايَرة: هذا تعديل يدوي بدليل ميداني محدود، ومسجَّل كي يُعاد ضبطه
عند توفر آبار بنتيجة معروفة. السكربت لا يقرأ آبارًا ولا يبحث عن أفضل أوزان:
يأخذ الأوزان كما تُعطى له ويكتبها مع سببها.

    python3 pipeline/retune_weights.py --package data/packages/amran_khamir_kharif_banisuraim.nabaa.json \
        --weights '{"geology":0.28,"structure":0.05,"ndvi":0.17,"vv-db":0.13,"rain":0.12,"slope":0.15,"relief":0.10}' \
        --reason-file /tmp/reason.txt --history data/packages/amran_khamir_kharif_banisuraim.weights.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))

from nabaa_pipeline.package import build_package, validate_package, write_package  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--package", required=True)
    parser.add_argument("--weights", required=True, help="JSON: مفتاح العامل → الوزن")
    parser.add_argument("--reason-file", required=True)
    parser.add_argument("--history", required=True, help="ملف سجل التغييرات، يُنشأ إن لم يوجد")
    parser.add_argument("--also-public", default=None)
    args = parser.parse_args()

    weights = json.loads(args.weights)
    total = sum(weights.values())
    if abs(total - 1.0) > 1e-9:
        raise SystemExit(f"مجموع الأوزان {total} وليس 1.")

    with open(args.package, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    old = {entry["key"]: entry["weight"] for entry in payload["weights"]}
    factors = {layer["key"]: layer for layer in payload["layers"] if layer["kind"] == "factor"}
    if set(weights) != set(old):
        raise SystemExit(f"مفاتيح الأوزان لا تطابق العوامل: {sorted(weights)} مقابل {sorted(old)}")

    potential = payload["layers"][0]
    if potential["key"] != "potential":
        raise SystemExit("الطبقة الأولى ليست طبقة الأولوية.")
    cells = len(potential["values"])
    rebuilt = []
    for index in range(cells):
        total_value = 0.0
        for key, weight in weights.items():
            total_value += weight * factors[key]["values"][index]
        rebuilt.append(int(round(total_value)))
    potential["values"] = rebuilt

    payload["weights"] = [{"key": key, "weight": weight} for key, weight in weights.items()]
    reason = open(args.reason_file, encoding="utf-8").read().strip()
    potential["gaps"] = (
        potential.get("gaps", "").split(" الأوزان ")[0]
        + " الأوزان غير معايرة على آبار معروفة النتيجة، فالثقة تبقى «منخفضة». "
        "وقد غُيّر وزن الهيكل يدويًا بدليل ميداني محدود؛ التفصيل في سجل الأوزان في البيان."
    )

    package_out = build_package(payload)
    errors = validate_package(package_out)
    if errors:
        raise SystemExit("الحزمة لم تجتز التحقق:\n- " + "\n- ".join(errors))
    checksum = write_package(package_out, args.package)
    if args.also_public:
        write_package(package_out, args.also_public)

    history = {"changes": []}
    if os.path.exists(args.history):
        history = json.load(open(args.history, encoding="utf-8"))
    history["changes"].append(
        {
            "at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "from": old,
            "to": weights,
            "reason_ar": reason,
            "method": "manual retune on field evidence, not calibration",
            "refit_when": "عند وجود 20 بئرًا بنتيجة معروفة داخل النافذة على الأقل، 5 من كل صنف",
        }
    )
    with open(args.history, "w", encoding="utf-8") as handle:
        json.dump(history, handle, ensure_ascii=False, indent=2)

    print(json.dumps({"checksum": checksum, "cells": cells, "bytes": os.path.getsize(args.package),
                      "from": old, "to": weights}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
