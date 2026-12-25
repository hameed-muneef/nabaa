"""طبقات Earth Engine للحزمة: تُقرأ مرة، تُحوَّل إلى شبكة الحزمة، وتُحفظ أرقامها.

لا يُطبع المفتاح ولا يُكتب في أي ملف داخل المستودع: مساره يأتي من متغير بيئة
أو من وسيط سطر الأوامر فقط.
"""

from __future__ import annotations

import os

PROJECT = "nabaa-518802"
SERVICE_ACCOUNT = "nabaa-pipeline@nabaa-518802.iam.gserviceaccount.com"
KEY_ENV = "NABAA_GEE_KEY"

# النافذة الزمنية للطبقات المتحركة: سنة كاملة تنتهي قبل تاريخ البناء،
# كي لا تُقارن مواسم مختلفة بين طبقتين.
WINDOW_START = "2025-03-01"
WINDOW_END = "2026-03-01"


def initialize(key_path: str | None = None, project: str = PROJECT):
    import ee  # يُستورد هنا كي لا يحتاج البناء المحلي مكتبة Earth Engine

    path = key_path or os.environ.get(KEY_ENV)
    if not path or not os.path.exists(path):
        raise SystemExit(
            "مسار مفتاح Earth Engine غير موجود. مرّر --gee-key أو اضبط NABAA_GEE_KEY. "
            "المفتاح لا يُحفظ داخل المستودع."
        )
    credentials = ee.ServiceAccountCredentials(SERVICE_ACCOUNT, path)
    ee.Initialize(credentials=credentials, project=project)
    return ee


def region(ee, bbox: dict):
    return ee.Geometry.Rectangle([bbox["west"], bbox["south"], bbox["east"], bbox["north"]])


def elevation_image(ee):
    return ee.Image("USGS/SRTMGL1_003").select("elevation")


def slope_image(ee):
    return ee.Terrain.slope(elevation_image(ee))


def ndvi_image(ee, geom):
    collection = (
        ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED")
        .filterBounds(geom)
        .filterDate(WINDOW_START, WINDOW_END)
        .filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
    )
    return collection.median().normalizedDifference(["B8", "B4"]).rename("ndvi")


def sentinel1_vv_image(ee, geom):
    """VV بالديسيبل: مؤشر رطوبة سطح نسبي، وليس رطوبة تربة مقيسة."""
    collection = (
        ee.ImageCollection("COPERNICUS/S1_GRD")
        .filterBounds(geom)
        .filterDate(WINDOW_START, WINDOW_END)
        .filter(ee.Filter.eq("instrumentMode", "IW"))
        .filter(ee.Filter.listContains("transmitterReceiverPolarisation", "VV"))
        .select("VV")
    )
    return collection.mean().rename("vv_db")


def chirps_total_image(ee, geom):
    return (
        ee.ImageCollection("UCSB-CHG/CHIRPS/DAILY")
        .filterDate(WINDOW_START, WINDOW_END)
        .sum()
        .rename("rain_mm")
    )


def sample_cells(image, geom, bbox: dict, width: int, height: int, scale_m: int):
    """يعيد متوسط كل خلية من بكسلات الصورة، وعدد الخلايا التي لم تصلها قيمة.

    نستخدم sampleRectangle على صورة مُسقَطة بمقياس معروف، فتصل المصفوفة
    مرتبة (شمال→جنوب، غرب→شرق) ونوزّعها على شبكة الحزمة بنسبة الأبعاد.
    """
    projected = image.unmask(-9999.0).reproject(crs="EPSG:4326", scale=scale_m)
    band = image.bandNames().getInfo()[0]
    props = projected.sampleRectangle(region=geom).getInfo()["properties"]
    matrix = props[band]
    rows = len(matrix)
    cols = len(matrix[0]) if rows else 0
    if not rows or not cols:
        raise SystemExit(f"الصورة {band} أعادت مصفوفة فارغة.")

    totals = [0.0] * (width * height)
    counts = [0] * (width * height)
    for r in range(rows):
        line = min(height - 1, int(r * height / rows))
        for c in range(cols):
            value = matrix[r][c]
            if value is None or float(value) == -9999.0:
                continue
            col = min(width - 1, int(c * width / cols))
            index = line * width + col
            totals[index] += float(value)
            counts[index] += 1

    values = [round(totals[i] / counts[i], 4) if counts[i] else None for i in range(width * height)]
    missing = sum(1 for count in counts if count == 0)
    return values, missing
