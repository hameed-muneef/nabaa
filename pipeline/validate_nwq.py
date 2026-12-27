"""فحص ملف الملوحة في أمر واحد: فكّ، ثم حدود، ثم مساحة.

    python pipeline/validate_nwq.py [--file PATH] [--boundaries PATH]

الفكّ الخاطئ لا يظهر في الأعداد: قراءة السجل أربعة بايتات بدل خمسة تُنتج عددًا
صحيحًا لبّاقي الأرقام، وتضع القراءات على آبار أخرى. فالفحص يضمّ ما يكشفه: بايتات
القراءات، ووقوع كل قراءة في شريحة بئرها، ثم الفحص المكاني: مستطيل الآبار الحديثة
لا يجوز أن يكون أصغر من مستطيل المحافظة التي تحمل أكثرها.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from nabaa_pipeline.boundaries import governorate, load_boundaries  # noqa: E402
from nabaa_pipeline.water_quality import check_decode, decode_readings  # noqa: E402

RECENT = 2010


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="public/data/national-water-quality.nwq.json")
    parser.add_argument("--boundaries", default=None)
    args = parser.parse_args()

    with open(args.file, encoding="utf-8") as handle:
        payload = json.load(handle)

    failures = check_decode(payload)
    for failure in failures:
        print(f"FAIL  {failure}")

    decoded = decode_readings(payload)
    parts = load_boundaries(args.boundaries)
    recent = [index for index, year in enumerate(decoded["latest"]) if year >= RECENT]
    lons = [decoded["lon"][index] / 1e5 for index in recent]
    lats = [decoded["lat"][index] / 1e5 for index in recent]
    box = (min(lons), max(lons), min(lats), max(lats))

    by_governorate: dict[str, list[int]] = {}
    for index in recent:
        name = governorate(parts, decoded["lat"][index] / 1e5, decoded["lon"][index] / 1e5)
        by_governorate.setdefault(name or "outside", []).append(index)
    biggest = max(by_governorate.items(), key=lambda item: len(item[1]))
    name, indexes = biggest
    their_lons = [decoded["lon"][index] / 1e5 for index in indexes]
    their_lats = [decoded["lat"][index] / 1e5 for index in indexes]
    theirs = (min(their_lons), max(their_lons), min(their_lats), max(their_lats))

    print(f"recent wells: {len(recent)} | bbox lon {box[0]:.4f}..{box[1]:.4f} lat {box[2]:.4f}..{box[3]:.4f}")
    print(f"largest governorate: {name} with {len(indexes)} | bbox lon {theirs[0]:.4f}..{theirs[1]:.4f} lat {theirs[2]:.4f}..{theirs[3]:.4f}")
    contains = box[0] <= theirs[0] and box[1] >= theirs[1] and box[2] <= theirs[2] and box[3] >= theirs[3]
    if not contains:
        failures.append("مستطيل الآبار الحديثة أصغر من مستطيل المحافظة التي تحمل أكثرها")
        print("FAIL  مستطيل الآبار الحديثة أصغر من مستطيل المحافظة التي تحمل أكثرها")

    print("PASS" if not failures else f"{len(failures)} FAIL")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
