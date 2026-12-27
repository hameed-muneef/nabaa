"""هجرة صيغة الحزمة: تضيف حقلًا مطلوبًا إلى حزم شُحنت قبل وجوده.

لماذا هجرة وليست إعادة بناء: القيم في الحزم القديمة صحيحة، والناقص حقل واحد
يُعلن الدقة التي حُسبت عليها الطبقة. إعادة البناء تغيّر كل رقم بلا سبب؛ الهجرة
تضيف الحقل، تعيد حساب التجزئة، وتعيد توليد المانيفست من الحزمة نفسها.

    python -m nabaa_pipeline.migrate public/packages/*.nabaa.json
"""

from __future__ import annotations

import json
import sys

from .manifest import write_manifest
from .package import PAYLOAD_KEYS, checksum_of, serialize
from .rock import load_class_grid, load_mapping, resample_nearest, unknown_codes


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


def main(argv: list[str]) -> int:
    for path in argv:
        changed = add_native_resolution(path)
        print(f"{path}: {'أُضيف ' + ', '.join(changed) if changed else 'لا تغيير'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
