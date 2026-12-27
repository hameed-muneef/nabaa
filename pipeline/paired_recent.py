"""المقارنة المزدوجة لبند 2010: داخل البئر الواحد، قبل 2010 وبعده.

السؤال الذي يجيب عنه هذا الملف: هل تحرّكت الملوحة، أم أن الشبكة عادت إلى آبار
أخرى؟ الفرق بين وسيطين مجمّعين لا يجيب: التجميع يوزن البئر بعدد زياراته. هنا
لكل بئر رقم قبل ورقم بعد، ثم يُؤخذ وسيط الفروق.

    python pipeline/paired_recent.py "Abyan Governorate" "Ma'rib Governorate"

يُخرج لكل محافظة: عدد الآبار الحديثة، وكم منها له قراءة قبل 2010، ووسيط الفروق،
والفروق فردًا فردًا حين تكون قليلة. البئر بلا قراءة قبل 2010 يُعدّ ويُعلن، لا يُسقط.
"""

from __future__ import annotations

import json
import statistics
import sys
import urllib.request

BOUNDARIES = (
    "https://www.geoboundaries.org/data/snapshots/"
    "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/"
    "gbOpen/YEM/ADM1/geoBoundaries-YEM-ADM1.geojson"
)
RECENT = 2010


def load_boundaries(path: str | None = None) -> list[tuple[str, list, float, float, float, float]]:
    if path:
        with open(path, encoding="utf-8") as handle:
            geo = json.load(handle)
    else:
        # geoBoundaries يردّ 403 على طلب بلا وكيل، فالطلب يُعلن نفسه.
        request = urllib.request.Request(BOUNDARIES, headers={"User-Agent": "nabaa-pipeline/1.0"})
        with urllib.request.urlopen(request, timeout=90) as response:
            geo = json.load(response)
    parts = []
    for feature in geo["features"]:
        name = feature["properties"].get("shapeName")
        geometry = feature["geometry"]
        polygons = (
            geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        )
        for polygon in polygons:
            ring = polygon[0]
            xs = [point[0] for point in ring]
            ys = [point[1] for point in ring]
            parts.append((name, ring, min(xs), max(xs), min(ys), max(ys)))
    return parts


def inside(lon: float, lat: float, ring: list) -> bool:
    found = False
    previous = len(ring) - 1
    for current in range(len(ring)):
        x1, y1 = ring[current]
        x2, y2 = ring[previous]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            found = not found
        previous = current
    return found


def governorate(parts, lat: float, lon: float) -> str | None:
    for name, ring, west, east, south, north in parts:
        if west <= lon <= east and south <= lat <= north and inside(lon, lat, ring):
            return name
    return None


def paired(rows: list[dict], parts, name: str) -> None:
    wells: dict[str, list[tuple[int, int]]] = {}
    for row in rows:
        try:
            ec = float(row["Electrical_Conductivity__uS_cm_"])
            lat = float(row["LATITUDE"])
            lon = float(row["LONGITUDE"])
        except (TypeError, ValueError, KeyError):
            continue
        date = (row.get("DATE") or "").strip().split("/")
        if not (len(date) == 3 and len(date[2]) == 4 and date[2].isdigit()):
            continue
        wells.setdefault(str(row["NR"]), []).append((int(round(ec)), int(date[2])))

    table = []
    no_before = 0
    for well, readings in wells.items():
        if max(year for _, year in readings) < RECENT:
            continue
        before = [ec for ec, year in readings if year < RECENT]
        after = [ec for ec, year in readings if year >= RECENT]
        if not before:
            no_before += 1
            continue
        table.append(
            (
                well,
                statistics.median(before),
                statistics.median(after),
                statistics.median(after) - statistics.median(before),
            )
        )

    diffs = [item[3] for item in table]
    print(f"== {name}")
    print(f"   recent wells with both before and after: {len(table)}")
    print(f"   recent wells with no pre-2010 reading:   {no_before}")
    if not diffs:
        print("   no paired well: no direction can be claimed")
        return
    print(f"   median of per-well differences: {statistics.median(diffs):+.0f}")
    print(
        "   up {} / down {} / flat {} | min {:+.0f} | max {:+.0f}".format(
            sum(1 for diff in diffs if diff > 0),
            sum(1 for diff in diffs if diff < 0),
            sum(1 for diff in diffs if diff == 0),
            min(diffs),
            max(diffs),
        )
    )
    if len(table) <= 20:
        for well, before, after, diff in table:
            print(f"   {well}: before {before:.0f} after {after:.0f} diff {diff:+.0f}")


def main() -> None:
    from nabaa_pipeline.water_quality import fetch_rows

    argv = sys.argv[1:]
    rows_path = None
    boundaries_path = None
    if "--boundaries" in argv:
        at = argv.index("--boundaries")
        boundaries_path = argv[at + 1]
        del argv[at : at + 2]
    if "--rows" in argv:
        at = argv.index("--rows")
        rows_path = argv[at + 1]
        del argv[at : at + 2]
    names = argv or ["Abyan Governorate", "Ma'rib Governorate"]
    parts = load_boundaries(boundaries_path)
    if rows_path:
        with open(rows_path, encoding="utf-8") as handle:
            rows = json.load(handle)
    else:
        rows = fetch_rows()
    by_governorate: dict[str, list[dict]] = {name: [] for name in names}
    for row in rows:
        try:
            lat = float(row["LATITUDE"])
            lon = float(row["LONGITUDE"])
        except (TypeError, ValueError, KeyError):
            continue
        found = governorate(parts, lat, lon)
        if found in by_governorate:
            by_governorate[found].append(row)
    for name in names:
        paired(by_governorate[name], parts, name)


if __name__ == "__main__":
    main()
