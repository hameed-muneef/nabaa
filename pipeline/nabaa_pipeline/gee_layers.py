"""طبقات Earth Engine للحزمة: تُقرأ مرة، تُحوَّل إلى شبكة الحزمة، وتُحفظ أرقامها.

لا يُطبع المفتاح ولا يُكتب في أي ملف داخل المستودع: مساره يأتي من متغير بيئة
أو من وسيط سطر الأوامر فقط.
"""

from __future__ import annotations

import io
import os
import urllib.request

import numpy as np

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


def sample_cells(image, geom, bbox: dict, width: int, height: int, scale_m: int | None = None):
    """يقرأ شبكة الطبقة بطلب تنزيل واحد بأبعاد الحزمة نفسها.

    كان هذا الدالة تستخدم sampleRectangle، وهي تُعيد مصفوفة بأبعاد تختارها Earth Engine
    ثم تُوزَّع على شبكة الحزمة بالفهرسة int(r * height / rows). النتيجة أن خلايا تقع على
    حدود تقسيم الطلب لم يكن لها مصدر، فبقيت صفرية أو مُلئت لاحقًا، وظهرت كخطوط انخفاض
    عند أرباع الشبكة (الأعمدة 66 و133 و200، والصفوف 83 و166 و249 من 267×333). قِيست
    في الحزمة: العمود أقل من جاريه في 99% من الصفوف، والصف أقل من جاريه في 98% من
    الأعمدة، في أربع طبقات من Earth Engine فقط، ولا شيء منها في الطبقات المحلية.

    getDownloadURL بأبعاد صريحة يعيد مصفوفة واحدة على الشبكة المطلوبة بلا تقسيم،
    فلا توجد حدود داخلية أصلًا. الصورة تُقنَّع بـ -9999 كي تُعدّ الخلايا الفارغة.
    """
    band = image.bandNames().getInfo()[0]
    url = image.unmask(-9999.0).getDownloadURL(
        {
            "region": geom,
            "dimensions": f"{width}x{height}",
            "crs": "EPSG:4326",
            "format": "NPY",
        }
    )
    payload = urllib.request.urlopen(url, timeout=300).read()
    matrix = np.load(io.BytesIO(payload))[band]
    rows, cols = matrix.shape
    if rows != height or cols != width:
        raise SystemExit(f"الشبكة العائدة {cols}×{rows} لا تطابق المطلوبة {width}×{height}.")
    values: list[float | None] = []
    missing = 0
    for row in matrix:
        for value in row:
            number = float(value)
            if not np.isfinite(number) or number == -9999.0:
                values.append(None)
                missing += 1
            else:
                values.append(round(number, 4))
    return values, missing
