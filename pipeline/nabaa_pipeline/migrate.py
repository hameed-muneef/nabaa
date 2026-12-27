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
from .package import checksum_of, serialize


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


def main(argv: list[str]) -> int:
    for path in argv:
        changed = add_native_resolution(path)
        print(f"{path}: {'أُضيف ' + ', '.join(changed) if changed else 'لا تغيير'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
