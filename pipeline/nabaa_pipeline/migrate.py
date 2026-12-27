"""هجرة صيغة الحزمة: تضيف حقلًا مطلوبًا إلى حزم شُحنت قبل وجوده.

لماذا هجرة وليست إعادة بناء: القيم في الحزم القديمة صحيحة، والناقص حقل واحد
يُعلن الدقة التي حُسبت عليها الطبقة. إعادة البناء تغيّر كل رقم بلا سبب؛ الهجرة
تضيف الحقل، تعيد حساب التجزئة، وتعيد توليد المانيفست من الحزمة نفسها.

    python -m nabaa_pipeline.migrate public/packages/*.nabaa.json
"""

from __future__ import annotations

import json
import os
import sys

from .manifest import write_manifest
from .package import PAYLOAD_KEYS, checksum_of, serialize
from .derive import Window, mean_elevation
from .hgt import mosaic, read_hgt
from .rock import load_class_grid, load_mapping, resample_nearest, unknown_codes
from .wells import build_block, read_register, select


def add_native_resolution(path: str) -> list[str]:
    """يضيف nativeResolutionDeg لكل طبقة تفتقده، ويعيد أسماء ما تغيّر."""
    with open(path, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    cell = (payload.get("grid") or {}).get("cellSizeDeg")
    changed: list[str] = []
    for layer in payload.get("layers", []):
        if "nativeResolutionDeg" not in layer:
            # الطبقات المشحونة حُسبت على شبكة حزمتها، فدقتها هي خلية الشبكة.
            layer["nativeResolutionDeg"] = cell
            changed.append(layer["key"])
    if not changed:
        return []
    package["checksum"] = checksum_of(payload)
    body = '{"payload":' + serialize(payload) + ',"checksum":"' + package["checksum"] + '"}'
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    write_manifest(path)
    return changed


def add_rock_class(path: str, rock_csv: str, mapping_path: str) -> dict:
    """يضيف طبقة rock-class إلى حزمة قائمة، على شبكة الحزمة نفسها.

    إضافة طبقة ليست إعادة بناء: بقية الطبقات تبقى كما هي حرفًا بحرف، والقيم
    الجديدة تُعاين من تسليم GLiM. تُعلن في الحزمة كما تُعلن الطبقات الأخرى،
    والمانيفست يُعاد توليده من الحزمة.
    """
    with open(path, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    grid, bbox = payload["grid"], payload["bbox"]
    mapping = load_mapping(mapping_path)
    values, report = resample_nearest(
        load_class_grid(rock_csv),
        bbox["west"], bbox["south"], bbox["east"], bbox["north"],
        grid["width"], grid["height"],
    )
    stray = unknown_codes(values, mapping)
    if stray:
        raise SystemExit(f"رموز خارج التربيط: {stray}. لا تُشحن.")
    used = sorted(set(values))
    layer = {
        "key": "rock-class",
        "labelAr": "المجموعة الصخرية (GLiM)",
        "kind": "factor",
        "classKind": "lithological-group",
        "source": mapping.get("source", "GLiM v1.0"),
        "sourceDate": "2012-09-12",
        "gaps": (
            "مجموعة صخرية عريضة لا تكوين مسمّى: GLiM بمقياس 1:3,750,000 يقول "
            "«صخور رسوبية كربوناتية» ولا يقول «حجر عمران الجيري». "
            "الرمز من التسليم على شبكة 0.005°، معاين بأقرب جار على شبكة الحزمة."
        ),
        "nativeResolutionDeg": report["nativeResolutionDeg"],
        "values": values,
    }
    payload["layers"] = [item for item in payload["layers"] if item.get("key") != "rock-class"]
    payload["layers"].insert(1, layer)
    payload["rockClasses"] = {
        str(code): {
            "class": mapping["code_to_class"][str(code)],
            "nameAr": mapping["class_names_ar"][mapping["code_to_class"][str(code)]],
            "nameEn": (mapping.get("class_names_en") or {}).get(
                mapping["code_to_class"][str(code)], ""
            ),
        }
        for code in used
    }
    ordered = {key: payload[key] for key in PAYLOAD_KEYS if key in payload}
    package["payload"] = ordered
    package["checksum"] = checksum_of(ordered)
    body = '{"payload":' + serialize(ordered) + ',"checksum":"' + package["checksum"] + '"}'
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    write_manifest(path)
    return {"codes": used, "outsideCells": report["outsideCells"], "checksum": package["checksum"]}


def add_elevation_layer(path: str, dem_dir: str) -> dict:
    """يضيف طبقة elevation (متوسط الارتفاع لكل خلية) إلى حزمة قائمة.

    الارتفاع يُقرأ من نفس ملفات SRTM التي اشتُق منها الانحدار والفرق الارتفاعي،
    على شبكة الحزمة نفسها. الفرق الارتفاعي (relief) ليس ارتفاعًا: الأول مدى
    محلي والثاني منسوب مطلق، ولا يُكتب أحدهما تحت اسم الآخر.
    """
    with open(path, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    grid, bbox = payload["grid"], payload["bbox"]
    tiles = []
    for lon in range(int(bbox["west"] // 1), int(bbox["east"] // 1) + 1):
        name = f"N{int(bbox['north'] // 1):02d}E{lon:03d}"
        tile_path = os.path.join(dem_dir, f"{name}.hgt.gz")
        if not os.path.exists(tile_path):
            raise SystemExit(f"ملف ارتفاع مفقود: {tile_path}")
        tiles.append(read_hgt(tile_path, tile=name))
    source_grid = mosaic(tiles) if len(tiles) > 1 else tiles[0]
    win = Window(
        west=bbox["west"], south=bbox["south"], east=bbox["east"], north=bbox["north"],
        width=grid["width"], height=grid["height"],
    )
    elevation = [int(round(value)) for value in mean_elevation(source_grid, win)]
    layer = {
        "key": "elevation",
        "labelAr": "الارتفاع (م فوق سطح البحر)",
        "kind": "factor",
        "source": "SRTM 1-arc-second عبر AWS Open Data (elevation-tiles-prod/skadi)",
        "sourceDate": "2026-12-27",
        "gaps": (
            "متوسط ارتفاع الخلية من شبكة 1 ثانية قوسية. ارتفاع لا منسوب ماء: "
            "لا يقول شيئًا عن عمق الماء ولا عن الطبقة الحاملة."
        ),
        "nativeResolutionDeg": grid["cellSizeDeg"],
        "values": elevation,
    }
    payload["layers"] = [item for item in payload["layers"] if item.get("key") != "elevation"]
    insert_at = next(
        (index + 1 for index, item in enumerate(payload["layers"]) if item.get("key") == "rock-class"),
        1,
    )
    payload["layers"].insert(insert_at, layer)
    ordered = {key: payload[key] for key in PAYLOAD_KEYS if key in payload}
    package["payload"] = ordered
    package["checksum"] = checksum_of(ordered)
    body = '{"payload":' + serialize(ordered) + ',"checksum":"' + package["checksum"] + '"}'
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    write_manifest(path)
    return {
        "checksum": package["checksum"],
        "minM": min(elevation),
        "maxM": max(elevation),
        "meanM": round(sum(elevation) / len(elevation), 1),
    }


def add_wells_block(path: str, register_csv: str, *, source: str, source_date: str,
                    depth_by_id: str | None = None) -> dict:
    """يبني كتلة الآبار في حزمة قائمة من سجل خارجي، بلا إعادة بناء بقية الطبقات.

    الدمج بالمعرّف لا بالإضافة: صفوف تقع في مستطيلين متقاطعين تُحسب مرة واحدة،
    وإلا ضاعف أي مجموع يمتد على المستطيلين 584 بئرًا.
    """
    with open(path, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    rows = read_register(register_csv)
    seen_ids: set[str] = set()
    unique_rows = []
    duplicates = 0
    for row in rows:
        identifier = str(row.get("id", "")).strip()
        if identifier in seen_ids:
            duplicates += 1
            continue
        seen_ids.add(identifier)
        unique_rows.append(row)
    depth = None
    if depth_by_id:
        from .wells import read_depth_by_id

        depth = read_depth_by_id(depth_by_id)
    points, selection = select(unique_rows, payload["bbox"], depth_by_id=depth)
    selection["duplicateIds"] = duplicates
    block = build_block(
        points,
        source=source,
        source_date=source_date,
        bbox=payload["bbox"],
        rows_in_source_file=len(rows),
        selection=selection,
        depth_source="wec_map" if depth else "لا تبويب عمق متاح لهذه المنطقة",
    )
    payload["wells"] = block
    payload["wellBaseline"] = {
        "count": block["resolvedCount"],
        "source": source,
        "note": (
            "مواقع مسجّلة بلا حالة: لا نسبة جفاف تُحسب، ولا عمق مسجّل. "
            "الحصر بالمستطيل لا بالمحافظة."
        ),
    }
    ordered = {key: payload[key] for key in PAYLOAD_KEYS if key in payload}
    package["payload"] = ordered
    package["checksum"] = checksum_of(ordered)
    body = '{"payload":' + serialize(ordered) + ',"checksum":"' + package["checksum"] + '"}'
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(body)
    write_manifest(path)
    return {
        "checksum": package["checksum"],
        "count": block["count"],
        "typeCounts": block["typeCounts"],
        "resolvedCount": block["resolvedCount"],
        "duplicateIds": duplicates,
    }


def main(argv: list[str]) -> int:
    for path in argv:
        changed = add_native_resolution(path)
        print(f"{path}: {'أُضيف ' + ', '.join(changed) if changed else 'لا تغيير'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
