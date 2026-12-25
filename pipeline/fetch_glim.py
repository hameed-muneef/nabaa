"""ينزّل GLiM v1.0 لمنطقة الحزمة ويحفظها GeoJSON في المستودع.

يحتاج pygeoglim (وpyarrow وgeopandas): أدوات تنزيل فقط، لا يحتاجها البناء.
    python3 pipeline/fetch_glim.py --out data/geology/glim-ye-highlands-01.geojson
"""

from __future__ import annotations

import argparse
import json
import os

SOURCE = (
    "GLiM v1.0 — Hartmann, J. & Moosdorf, N. (2012), The new global lithological map database "
    "GLiM, Geochem. Geophys. Geosyst. 13, Q12004, doi:10.1029/2012GC004370"
)
LICENCE = "CC BY 3.0 (GLiM; PANGAEA doi:10.1594/PANGAEA.788537)"
NOTE = (
    "مقياس 1:3,750,000. المضلع يغطي كيلومترات، فصنف الخلية 111 م هو صنف المضلع "
    "الذي يقع فيه مركزها، لا حدًّا صخريًا مقيسًا ميدانيًا."
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--west", type=float, default=44.10)
    parser.add_argument("--south", type=float, default=15.30)
    parser.add_argument("--east", type=float, default=44.30)
    parser.add_argument("--north", type=float, default=15.50)
    parser.add_argument("--out", default="data/geology/glim-ye-highlands-01.geojson")
    args = parser.parse_args()

    from shapely.geometry import box as rect
    from pygeoglim import fetch_glim

    frame = fetch_glim(rect(args.west, args.south, args.east, args.north))
    features = []
    for _, row in frame.iterrows():
        features.append(
            {
                "type": "Feature",
                "properties": {"xx": row["xx"], "Litho": row["Litho"], "IDENTITY_": row["IDENTITY_"]},
                "geometry": json.loads(json.dumps(row["geometry"].__geo_interface__)),
            }
        )
    document = {
        "type": "FeatureCollection",
        "source": SOURCE,
        "licence": LICENCE,
        "resolutionNote": NOTE,
        "bbox": [args.west, args.south, args.east, args.north],
        "features": features,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(document, handle, ensure_ascii=False)
    print(json.dumps({"path": args.out, "features": len(features),
                      "bytes": os.path.getsize(args.out),
                      "classes": sorted({f["properties"]["xx"] for f in features})},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
