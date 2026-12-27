"""ملف ملوحة المياه الوطني: قراءات التوصيل الكهربائي من شبكة NWRMIS.

ثلاثة قرارات تحكم هذا الملف، وكلها معلنة في رأسه:
- القراءات تُشحن صفًّا بصف لا ملخّصًا لبئر: الوسيط داخل دائرة يُحسب من كل قراءة،
  ووسيط وسائط الآبار إحصاء آخر يختلف بالضبط حيث تتكرر الزيارات بغير تساوٍ.
- السنة تُقرأ من آخر أربعة محارف في DATE (الصيغة يوم/شهر/سنة، واليوم بلا صفر
  بادئ). تاريخ غير مفهوم يُسقط السنة ولا يُخمَّن.
- التوصيل يُخزَّن uint16. قيمة تتجاوز 65,535 تُبطل البناء بدل أن تُلتفّ.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import json
import os
import struct
import urllib.parse
import urllib.request
from typing import Any

from .boundaries import SOURCE as BOUNDARY_SOURCE
from .boundaries import governorate, load_boundaries

LAYER = (
    "https://services2.ec2.arcgis.com/gmEC1e2ecZnyynki/arcgis/rest/services/"
    "YEM_NWRMIS_WQ/FeatureServer/0/query"
).replace("ec2.arcgis", "arcgis")

POINTS_LAYER = (
    "https://services2.arcgis.com/gmEC1e2ecZnyynki/arcgis/rest/services/"
    "NWRMIS_all_well_points/FeatureServer/0/query"
)

PAGE = 1000
POINTS_PAGE = 2000
EC_MAX_UINT16 = 65_535
STATISTIC = (
    "وسيط وسائط الآبار: لكل بئر مراقبة وسيطه هو، ثم وسيط تلك الوسائط. "
    "لا وسيط كل القراءات المجمّعة"
)
YEAR_OFFSET = 1900
YEAR_MAX = 2155


def fetch_rows(limit: int | None = None) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    while True:
        params = {
            "where": "1=1",
            "outFields": "NR,DATE,LATITUDE,LONGITUDE,Electrical_Conductivity__uS_cm_",
            "returnGeometry": "false",
            "resultOffset": len(rows),
            "resultRecordCount": PAGE,
            "orderByFields": "ObjectId",
            "f": "json",
        }
        with urllib.request.urlopen(LAYER + "?" + urllib.parse.urlencode(params), timeout=60) as response:
            payload = json.load(response)
        features = payload.get("features", [])
        if not features:
            break
        rows.extend(feature["attributes"] for feature in features)
        if len(features) < PAGE:
            break
        if limit and len(rows) >= limit:
            break
    return rows


def fetch_points() -> list[tuple[float, float]]:
    """نقاط طبقة الآبار كلها (NWRMIS_all_well_points).

    الطبقة multipoint بإسقاط Web Mercator، فالإحداثيات في geometry.points لا في
    x/y، وتُطلب بـoutSR=4326 لتعود بالدرجات. تُجلب لأن البطاقة تحتاج مقامًا
    للغطاء: كم نقطة بئر في المحافظة، لا كم بئرًا نجت من الترشيح.
    """
    points: list[tuple[float, float]] = []
    last = -1
    while True:
        params = {
            "where": f"FID>{last}",
            "outFields": "FID",
            "returnGeometry": "true",
            "outSR": "4326",
            "resultRecordCount": POINTS_PAGE,
            "orderByFields": "FID",
            "f": "json",
        }
        with urllib.request.urlopen(
            POINTS_LAYER + "?" + urllib.parse.urlencode(params), timeout=90
        ) as response:
            payload = json.load(response)
        features = payload.get("features", [])
        if not features:
            break
        for feature in features:
            coordinates = (feature.get("geometry") or {}).get("points") or []
            if coordinates:
                points.append((float(coordinates[0][0]), float(coordinates[0][1])))
        last = features[-1]["attributes"]["FID"]
        if len(features) < POINTS_PAGE:
            break
    return points


def fetch_levels() -> list[dict[str, Any]]:
    """صفوف فيها منسوب ماء جوفيّ مسجّل، من الطبقة نفسها.

    المنسوب موجود في YEM_NWRMIS_WQ على 71,625 صفًّا، ولم يدخل السجل. يُجلب لأنه
    يسمح بجدول معدلات الجفاف حسب فئة العمق ونوع البئر، بشرط أن يُربط بسجل يحمل
    الحالة والنوع — والربط بالإحداثيات، لا بمفتاح.
    """
    rows: list[dict[str, Any]] = []
    last = -1
    while True:
        params = {
            "where": f"Groundwater_Level__m_ IS NOT NULL AND ObjectId>{last}",
            "outFields": "ObjectId,NR,LATITUDE,LONGITUDE,Groundwater_Level__m_",
            "returnGeometry": "false",
            "resultRecordCount": PAGE,
            "orderByFields": "ObjectId",
            "f": "json",
        }
        with urllib.request.urlopen(LAYER + "?" + urllib.parse.urlencode(params), timeout=90) as response:
            payload = json.load(response)
        features = payload.get("features", [])
        if not features:
            break
        rows.extend(feature["attributes"] for feature in features)
        last = features[-1]["attributes"]["ObjectId"]
        if len(features) < PAGE:
            break
    return rows


def basin_dry_rates(
    levels: list[dict[str, Any]],
    register: list[dict[str, Any]],
    radius_m: float = 200,
    bands: tuple[float, float] = (15, 60),
    sources: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """معدل الجفاف حسب فئة العمق إلى الماء ونوع البئر، بالبسط والمقام.

    النسبة بلا مقامها هي العيب الذي دار عليه اليوم، فكل صف هنا يحمل البسط
    والمقام وحدود الفئة، لا النسبة وحدها. والربط بين السجل والمنسوب بالإحداثيات
    داخل نصف قطر معلن، لأن المفتاح المشترك غير موجود.
    """
    import math

    per_well: dict[str, list[tuple[float, float, float]]] = {}
    for row in levels:
        try:
            lat = float(row["LATITUDE"])
            lon = float(row["LONGITUDE"])
            level = float(row["Groundwater_Level__m_"])
        except (TypeError, ValueError, KeyError):
            continue
        per_well.setdefault(str(row["NR"]), []).append((lat, lon, level))
    import statistics

    wells = [
        (values[0][0], values[0][1], statistics.median([level for _, _, level in values]))
        for values in per_well.values()
    ]
    cell = 0.05
    index: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    for lat, lon, level in wells:
        index.setdefault((int(math.floor(lat / cell)), int(math.floor(lon / cell))), []).append(
            (lat, lon, level)
        )

    def nearest(lat: float, lon: float) -> tuple[float, float | None]:
        row = int(math.floor(lat / cell))
        col = int(math.floor(lon / cell))
        span = int(math.ceil(radius_m / 1000 / (cell * 111.32))) + 1
        cos = math.cos(math.radians(lat))
        best, distance = None, float("inf")
        for i in range(row - span, row + span + 1):
            for j in range(col - span, col + span + 1):
                for well_lat, well_lon, level in index.get((i, j), ()):
                    d = math.hypot((well_lat - lat) * 111_320, (well_lon - lon) * 111_320 * cos)
                    if d < distance:
                        distance, best = d, level
        return distance, best

    def band_of(level: float) -> str:
        if level < bands[0]:
            return f"<{bands[0]:g}"
        if level <= bands[1]:
            return f"{bands[0]:g}-{bands[1]:g}"
        return f">{bands[1]:g}"

    names = [f"<{bands[0]:g}", f"{bands[0]:g}-{bands[1]:g}", f">{bands[1]:g}"]
    tally: dict[str, dict[str, dict[str, int]]] = {}
    joined = 0
    for row in register:
        try:
            lat = float(row["lat"])
            lon = float(row["lon"])
        except (TypeError, ValueError, KeyError):
            continue
        distance, level = nearest(lat, lon)
        if level is None or distance > radius_m:
            continue
        joined += 1
        well_type = str(row.get("well_type") or "other")
        status = str(row.get("status") or "blank")
        bucket = tally.setdefault(well_type, {}).setdefault(band_of(level), {})
        bucket[status] = bucket.get(status, 0) + 1
    by_type = {}
    for well_type, bands_map in tally.items():
        by_type[well_type] = [
            {
                "band": name,
                "dry": bands_map.get(name, {}).get("dry", 0),
                "operating": bands_map.get(name, {}).get("operating", 0),
                "abandoned": bands_map.get(name, {}).get("abandoned", 0),
                "intermittent": bands_map.get(name, {}).get("intermittent", 0),
                "blank": bands_map.get(name, {}).get("blank", 0),
                "total": sum(bands_map.get(name, {}).values()),
            }
            for name in names
        ]
    return {
        "bands": names,
        "bandEdgesM": list(bands),
        "joinRadiusM": radius_m,
        "rateDefinition": "dry / (dry + operating)؛ المقام لا يشمل المهجور والمتقطع والفراغ",
        "joinedWells": joined,
        "registerWells": len(register),
        "byType": by_type,
        "sources": sources or {},
        "note": (
            "الربط بالإحداثيات لأن المفتاح المشترك غير موجود: NR في طبقة الماء و"
            "معرّفات السجل لا تتقاطع. فالنسبة تعتمد على نصف القطر، وهو معلن هنا "
            "لأنه جزء من الرقم لا تفصيل عنه."
        ),
    }


def parse_date(text: Any) -> tuple[int | None, int | None]:
    """سنة وشهر من نص يوم/شهر/سنة.

    السنة من آخر أربعة محارف، والشهر من المقطع الأول بعد اليوم. أي نص لا يطابق
    هذا الشكل يُعيد (None, None): السنة المفقودة تُعلن، لا تُخمَّن من تاريخ مشابه.
    """
    if not isinstance(text, str):
        return None, None
    value = text.strip()
    parts = value.split("/")
    if len(parts) != 3:
        return None, None
    day, month, year = parts[0].strip(), parts[1].strip(), parts[2].strip()
    if len(year) != 4 or not year.isdigit():
        return None, None
    if not day.isdigit() or not month.isdigit():
        return None, None
    year_value = int(year)
    month_value = int(month)
    if not (YEAR_OFFSET <= year_value <= YEAR_MAX) or not (1 <= month_value <= 12):
        return None, None
    return year_value, month_value


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """يجمع القراءات في بئر واحد لكل NR، ويحفظ كل قراءة بسنتها."""
    wells: dict[str, dict[str, Any]] = {}
    readings: list[tuple[int, int, int]] = []  # (well index, ec, year)
    dropped_no_year = 0
    dropped_no_ec = 0
    for row in rows:
        ec = _number(row.get("Electrical_Conductivity__uS_cm_"))
        lat = _number(row.get("LATITUDE"))
        lon = _number(row.get("LONGITUDE"))
        if ec is None:
            dropped_no_ec += 1
            continue
        if lat is None or lon is None:
            dropped_no_ec += 1
            continue
        year, _month = parse_date(row.get("DATE"))
        if year is None:
            dropped_no_year += 1
            continue
        if ec < 0 or ec > EC_MAX_UINT16:
            raise SystemExit(
                f"قيمة توصيل خارج uint16: {ec} عند {row.get('NR')}. "
                "الالتفاف الصامت أسوأ من بناء فاشل."
            )
        key = str(row.get("NR") or "").strip()
        if not key:
            continue
        well = wells.get(key)
        if well is None:
            well = {"index": len(wells), "lat": lat, "lon": lon, "readings": []}
            wells[key] = well
        well["readings"].append((int(round(ec)), year))
        readings.append((well["index"], int(round(ec)), year))

    # حارس الثبات: بئر بأكثر من قراءة وقيمة واحدة لكل قراءاته ليس قياسًا، بل
    # مجسّ يقرأ قيمة ثابتة أو إدخال افتراضي مرة واحدة. يُسقط ويُعلن، لا يُوزن.
    kept: dict[str, dict[str, Any]] = {}
    constant: list[tuple[str, int, int]] = []
    for key, well in wells.items():
        values = {ec for ec, _ in well["readings"]}
        if len(well["readings"]) > 1 and len(values) == 1:
            constant.append((key, next(iter(values)), len(well["readings"])))
            continue
        well["index"] = len(kept)
        kept[key] = well
    readings = [
        (well["index"], ec, year) for well in kept.values() for ec, year in well["readings"]
    ]
    ordered = sorted(kept.values(), key=lambda item: item["index"])
    years = sorted(year for _, _, year in readings)
    median_year = years[len(years) // 2] if years else None
    return {
        "wells": ordered,
        "readings": readings,
        "droppedNoYear": dropped_no_year,
        "droppedNoEc": dropped_no_ec,
        "medianYear": median_year,
        "constant": {
            "wells": len(constant),
            "readings": sum(count for _, _, count in constant),
            "values": sorted({value for _, value, _ in constant}),
            "ids": sorted(key for key, _, _ in constant),
        },
    }


def governorate_flags(wells: list[dict[str, Any]], parts: list) -> dict[str, Any]:
    """علم لكل محافظة: هل دخلتها الشبكة أصلًا؟

    الغياب غيابان: دائرة فارغة في محافظة تعمل فيها الشبكة ثغرة مكانية، ودائرة
    فارغة في محافظة لم تدخلها الشبكة أصلًا ثغرة في السجل كله. والعلم يفصل بينهما.
    """
    counts: dict[str, int] = {}
    names: list[str] = []
    for name, *_rest in parts:
        if name not in names:
            names.append(name)
    outside = 0
    for well in wells:
        found = governorate(parts, well["lat"], well["lon"])
        if found is None:
            outside += 1
        else:
            counts[found] = counts.get(found, 0) + 1
    return {
        "source": BOUNDARY_SOURCE,
        "items": [
            {"name": name, "hasSites": counts.get(name, 0) > 0, "wells": counts.get(name, 0)}
            for name in names
        ],
        "outside": outside,
        "note": (
            "الاسم كما تكتبه geoBoundaries، وفيه صنعاء مدينة مفصولة عن محافظة صنعاء. "
            "على التطبيق أن يطابق تسميته لهذه الأسماء، وإلا صار العلم بلا معنى."
        ),
    }


def source_layers(
    rows: list[dict[str, Any]],
    points: list[tuple[float, float]],
    parts: list | None,
    queried_at: str,
) -> dict[str, Any]:
    """مقامات طبقات المصدر لكل محافظة: كم صفًّا وكم نقطة قبل أي ترشيح.

    البطاقة تقول «صفر من 140,419 قراءة»: الرقم من الطبقة لا من الملف، لأن
    الملف مُرشَّح (55,147 قراءة و42,577 بئرًا)، ونسبة المقام المفلتر إلى اسم
    الطبقة خطأ في التسمية لا في الحساب.
    """
    per: dict[str, dict[str, int]] = {}
    if parts:
        for name, *_rest in parts:
            per.setdefault(name, {"wqRows": 0, "wellPoints": 0})
    without_coordinates = 0
    outside_rows = 0
    for row in rows:
        lat = _number(row.get("LATITUDE"))
        lon = _number(row.get("LONGITUDE"))
        if lat is None or lon is None:
            without_coordinates += 1
            continue
        found = governorate(parts, lat, lon) if parts else None
        if found is None:
            outside_rows += 1
        else:
            per[found]["wqRows"] += 1
    outside_points = 0
    for lon, lat in points:
        found = governorate(parts, lat, lon) if parts else None
        if found is None:
            outside_points += 1
        else:
            per[found]["wellPoints"] += 1
    return {
        "queriedAt": queried_at,
        "waterQuality": {
            "name": "YEM_NWRMIS_WQ",
            "url": LAYER.split("?")[0],
            "totalRows": len(rows),
            "rowsWithoutCoordinates": without_coordinates,
            "note": "كل صف قراءة محتملة، والملف يحمل 55,147 منها بعد الترشيح.",
        },
        "wellPoints": {
            "name": "NWRMIS_all_well_points",
            "url": POINTS_LAYER.split("?")[0],
            "totalPoints": len(points),
            "note": "كل نقطة بئر في الطبقة، لا الآبار التي نجت من الترشيح.",
        },
        "governorates": [
            {"name": name, "wqRows": counts["wqRows"], "wellPoints": counts["wellPoints"]}
            for name, counts in (per.items() if parts else [])
        ],
        "outside": {"wqRows": outside_rows, "wellPoints": outside_points},
        "boundarySource": BOUNDARY_SOURCE,
    }


def encode(aggregate_result: dict[str, Any], parts: list | None = None) -> dict[str, Any]:
    wells = aggregate_result["wells"]
    readings = aggregate_result["readings"]
    if len(wells) > 65_535:
        raise SystemExit("عدد الآبار يتجاوز uint16 لمؤشّر البئر في القراءات.")

    lon_bytes = b"".join(struct.pack("<i", int(round(well["lon"] * 100_000))) for well in wells)
    lat_bytes = b"".join(struct.pack("<i", int(round(well["lat"] * 100_000))) for well in wells)
    longest = max((len(well["readings"]) for well in wells), default=0)
    if longest > 65_535:
        raise SystemExit(f"بئر واحد بـ{longest} قراءة يتجاوز uint16 في العدّاد.")
    # القراءات مرتّبة بمؤشّر البئر: قراءات البئر تصير شريحة متصلة، والبحث لا
    # يمرّ على الملف كله في كل استعلام.
    ordered_readings = sorted(readings, key=lambda item: item[0])
    count_bytes = b"".join(struct.pack("<H", len(well["readings"])) for well in wells)
    reading_bytes = b"".join(
        struct.pack("<HHB", index, ec, year - YEAR_OFFSET) for index, ec, year in ordered_readings
    )
    years = sorted(year for _, _, year in readings)
    recent_years = [year for year in years if year >= 2010]
    return {
        "schemaVersion": 1,
        "source": "NWRMIS water-quality layer (YEM_NWRMIS_WQ), public ArcGIS feature service",
        "unit": "microsiemens per centimetre",
        "statistic": STATISTIC,
        "choice": (
            "القراءات مشحونة صفًّا بصف لأن البطاقة تحتاج وسيطًا لكل بئر على حدة. "
            + STATISTIC
            + ". التجميع يوزن البئر بعدد زياراته، والزيارات ليست عشوائية: عند "
            "13.13/45.38 (زنجبار) 381 بئرًا تعطي 2,780 وسيطًا للوسائط مقابل 3,770 "
            "مجمّعًا، والفرق كله من الآبار التي زُيرت أكثر. والسنة تُحسب بالمثل: وسيط "
            "سنوات الآبار التي دخلت الوسيط، لا وسيط سنوات كل القراءات. والرقم المجمّع "
            "يبقى متاحًا كرقم ثانٍ بوسمه، ولا يُطبع بدل الأول."
        ),
        "notes": {
            "boundaries": (
                "أي رقم محافظة في هذا الملف أو في وثيقة مشتقة منه يستخدم "
                "geoBoundaries ADM1 (2017). مجموعة OCHA ADM1 توزّع الآبار على "
                "المحافظات توزيعًا مختلفًا (تعز مثلًا تحمل عددًا مختلفًا من الآبار في "
                "المجموعتين)، و34 بئرًا تقع خارج الحدود الإحدى والعشرين. "
                "التطبيق لا يطبع اسم محافظة بجانب أي رقم."
            ),
            "recentClause": (
                "بند 2010 يُفعّل في محافظتين فقط، ولا اتجاه يُدّعى في أي منهما. "
                "أبين: 14 بئرًا حديثة، ولكل واحد منها قراءة قبل 2010 وأخرى بعده، "
                "ووسيط الفروق داخل البئر الواحد +75 ميكروسيمنز لكل سنتيمتر (9 صاعدة، "
                "4 هابطة، 1 ثابتة، والمدى -1,380 إلى +4,702). ووسيط القراءات الحديثة "
                "6,000 الذي ظهر أول الأمر كان أثر إعادة الزيارة: بئر واحد (ABY_C171) "
                "يحمل 333 قراءة بعد 2010 عند 6,000، وهو وحده يرفع الوسيط المجمّع. "
                "المقارنة المزدوجة لا تُظهر حركة، فلا يُقال إن الملوحة ارتفعت في أبين. "
                "مأرب: 1,284 بئرًا حديثة، لكن 1,280 منها بلا قراءة قبل 2010 أصلًا، "
                "فالمقارنة المزدوجة تقف على 4 آبار (وسيط الفروق +214)، وهذا لا يكفي "
                "لاتجاه. الخلاصة: الشبكة عادت إلى آبار أخرى، لا أن الماء تغيّر."
            ),
            "yearStatistic": (
                "السنة المطبوعة على البطاقة وسيط أحدث سنة لكل بئر داخل الدائرة "
                "(medianLatestYear)، لا وسيط وسنوات الآبار (perWellMedianYear). "
                "والفرق ليس لفظيًا: بئر بعشرين قراءة في 2003 وواحدة في 2019 وسيط "
                "سنته 2003 وأحدث سنة 2019، فوسيط الوسنوات يُرجع البئر الذي أُعيدت "
                "قراءته إلى الوراء. والفرق في هذا السجل صغير في معظم الدوائر لأن "
                "99.4% من الآبار زُيرت مرة واحدة: أكبر فرق وُجد داخل الشبكة أربع "
                "سنوات، عند تايز. والغياب يُعلن بعدّاد لا بتقدير: عدد الآبار التي "
                "آخر قراءة لها 2010 أو بعدها (recentWells)، فإن كان صفرًا فلا قراءة "
                "بعد 2010 في النطاق."
            ),
            "suspectedCeiling": (
                "قيمة 6,000 تظهر 1,232 مرة في السجل، منها 1,216 في ثلاثة آبار: "
                "ABY_C171 (500 من 736 قراءة، وفيه 226 قيمة مختلفة)، وTUB_C001 "
                "وTUB_C500 (358 قراءة لكل منهما، كلها 6,000). تُقرأ سقف جهاز محتملًا "
                "لا قياسًا، ولم تُسقط ولم تُشطب: البئر الذي يقيس يبقى، وإسقاط بئر لأن "
                "قيمة فيه لا تعجبنا عادة أسوأ من إبقائه. وأثر السقف على وسيط البئر "
                "نفسه: ABY_C171 من 6,000 إلى 5,030 لو حُذفت قيمته، وTUB_C001 "
                "وTUB_C500 لا تبقى لهما قراءة. وعلى مستوى الدائرة لا يتحرّك وسيط "
                "وسائط أبين: 3,166 قبل وبعد، لأن البئر صوت واحد من أربعة عشر."
            ),
        },
        "limits": {
            "medianReadingYear": aggregate_result["medianYear"],
            "recentYearThreshold": 2010,
            "recentWellCount": len({index for index, _, year in readings if year >= 2010}),
            "readingCount": len(readings),
            "wellCount": len(wells),
            "recentReadingShare": round(len(recent_years) / len(years), 4) if years else None,
            "coverageNote": (
                "الشبكة غربية ووسطى لا وطنية: الحديدة وحدها تحمل 44% من مواقع "
                "الشبكة و48% من الآبار ذات قراءة، ولا مواقع في حجة وشبوة والمهرة "
                "وسقطرى."
            ),
        },
        "dropped": {
            "noEc": aggregate_result["droppedNoEc"],
            "noYear": aggregate_result["droppedNoYear"],
            "constantWells": aggregate_result["constant"],
        },
        "arrays": {
            "lonE5": base64.b64encode(lon_bytes).decode("ascii"),
            "latE5": base64.b64encode(lat_bytes).decode("ascii"),
            "readingCount": base64.b64encode(count_bytes).decode("ascii"),
            "readings": base64.b64encode(reading_bytes).decode("ascii"),
        },
        "governorates": governorate_flags(wells, parts) if parts else None,
        "readingFields": ["wellIndex", "ec", "yearOffset1900"],
    }


BASIN_GOVERNORATES = ("Sana'a", "Amanat Al Asimah")


def load_register(paths: list[str], governorates: tuple[str, ...] = BASIN_GOVERNORATES) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """سجل الآبار المحلي: الحالة والنوع والإحداثيات، محدَّدًا بحوض صنعاء.

    السجل ليس في المستودع، فالملف يُثبَّت ببصمته في الرأس: من أعاد البناء يعرف
    أي نسخة أنتجت الأرقام.
    """
    import csv
    import hashlib

    rows: list[dict[str, Any]] = []
    sources: dict[str, Any] = {}
    for path in paths:
        with open(path, "rb") as handle:
            raw = handle.read()
        sources[os.path.basename(path)] = {
            "sha256": hashlib.sha256(raw).hexdigest(),
            "bytes": len(raw),
        }
        with open(path, encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                if row.get("gov") in governorates:
                    rows.append(row)
    return rows, {"register": sources, "governorates": list(governorates)}


def build(
    path: str,
    rows: list[dict[str, Any]] | None = None,
    boundaries_path: str | None = None,
    points: list[tuple[float, float]] | None = None,
    queried_at: str | None = None,
    register_paths: list[str] | None = None,
    levels: list[dict[str, Any]] | None = None,
    join_radius_m: float = 200,
) -> dict[str, Any]:
    rows = rows if rows is not None else fetch_rows()
    points = points if points is not None else fetch_points()
    parts = load_boundaries(boundaries_path)
    payload = encode(aggregate(rows), parts)
    payload["sourceLayers"] = source_layers(
        rows, points, parts, queried_at or datetime.date.today().isoformat()
    )
    if register_paths:
        register, sources = load_register(register_paths)
        sources["waterQualityLayer"] = LAYER.split("?")[0]
        sources["levelsSource"] = "Groundwater_Level__m_ في YEM_NWRMIS_WQ"
        payload["basinDryRates"] = basin_dry_rates(
            levels if levels is not None else fetch_levels(),
            register,
            join_radius_m,
            (15, 60),
            sources,
        )
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
    return payload


def write_manifest(nwq_path: str, manifest_path: str) -> dict[str, Any]:
    """مانيفست يُقرأ من الملف نفسه: البايتات والبصمة والأعداد والإحصاء والملاحظات.

    لا يُحرَّر بيد. اختبار على الملف المشحون يقارن بصمته ببصمة الملف، فانحراف
    واحد منهما عن الآخر يسقط الاختبار بدل أن يُشحن رقم لا يقابل ملفه.
    """
    with open(nwq_path, "rb") as handle:
        raw = handle.read()
    payload = json.loads(raw.decode("utf-8"))
    manifest = {
        "manifest_note": (
            "مولَّد من الملف. لا تُحرّره بيد: كل رقم فيه يُقرأ من الملف أو يُحسب من بايتاته."
        ),
        "file": os.path.basename(nwq_path),
        "schemaVersion": payload["schemaVersion"],
        "bytes": len(raw),
        "checksum": hashlib.sha256(raw).hexdigest(),
        "source": payload["source"],
        "unit": payload["unit"],
        "statistic": payload["statistic"],
        "counts": payload["limits"],
        "dropped": payload["dropped"],
        "notes": payload["notes"],
        "sourceLayers": payload.get("sourceLayers"),
        "basinDryRates": payload.get("basinDryRates"),
        "precache": False,
        "loadedBy": "src/data/water-quality.ts عبر fetchWaterQuality، ويُحفظ بعد أول قراءة",
    }
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return manifest


def decode_readings(payload: dict[str, Any]) -> dict[str, Any]:
    """يفكّ المصفوفات كما هي مشحونة: خمسة بايتات لكل قراءة.

    القراءة الخاطئة الشائعة أربعة بايتات (مؤشّر وتوصيل) بإسقاط بايت السنة، فتنزاح
    كل قراءة وتُنسب إلى بئر آخر. هذا الفكّ يعيد معه ما يكشف ذلك: انزياح الشريحة.
    """
    arrays = payload["arrays"]
    lon_raw = base64.b64decode(arrays["lonE5"])
    lat_raw = base64.b64decode(arrays["latE5"])
    count_raw = base64.b64decode(arrays["readingCount"])
    reading_raw = base64.b64decode(arrays["readings"])
    lon = list(struct.unpack(f"<{len(lon_raw) // 4}i", lon_raw))
    lat = list(struct.unpack(f"<{len(lat_raw) // 4}i", lat_raw))
    counts = list(struct.unpack(f"<{len(count_raw) // 2}H", count_raw))
    latest = [0] * len(lon)
    slice_errors = 0
    out_of_range = 0
    year_min, year_max = 9999, 0
    well = 0
    remaining = counts[0] if counts else 0
    for index in range(len(reading_raw) // 5):
        well_index, ec, year_offset = struct.unpack_from("<HHB", reading_raw, index * 5)
        if well_index != well:
            slice_errors += 1
        year = year_offset + YEAR_OFFSET
        year_min = min(year_min, year)
        year_max = max(year_max, year)
        if well_index < len(latest):
            if year > latest[well_index]:
                latest[well_index] = year
        else:
            out_of_range += 1
        remaining -= 1
        while remaining == 0 and well + 1 < len(counts):
            well += 1
            remaining = counts[well]
    return {
        "lon": lon,
        "lat": lat,
        "counts": counts,
        "readingBytes": len(reading_raw),
        "latest": latest,
        "sliceErrors": slice_errors,
        "outOfRange": out_of_range,
        "yearMin": year_min,
        "yearMax": year_max,
    }


def check_decode(payload: dict[str, Any]) -> list[str]:
    """الفحوص التي تكشف فكًّا خاطئًا. قائمة فارغة تعني أن الفكّ سليم."""
    decoded = decode_readings(payload)
    limits = payload["limits"]
    failures: list[str] = []
    if len(decoded["lon"]) != limits["wellCount"] or len(decoded["lat"]) != limits["wellCount"]:
        failures.append("عدد الآبار في المصفوفات لا يساوي limits.wellCount")
    if len(decoded["counts"]) != limits["wellCount"]:
        failures.append("طول readingCount لا يساوي عدد الآبار")
    if sum(decoded["counts"]) != limits["readingCount"]:
        failures.append("مجموع readingCount لا يساوي limits.readingCount")
    if decoded["readingBytes"] != 5 * limits["readingCount"]:
        failures.append("بايتات القراءات ليست خمسة لكل قراءة: الفكّ يفترض سجلًا آخر")
    if decoded["outOfRange"]:
        failures.append(
            f"{decoded['outOfRange']} قراءة بمؤشّر بئر خارج المدى: الفكّ أو المصفوفة تالفة"
        )
    if decoded["sliceErrors"]:
        failures.append(
            f"{decoded['sliceErrors']} قراءة لا تقع في شريحة بئرها: ترتيب المصفوفة أو الفكّ خاطئ"
        )
    if decoded["yearMax"] > YEAR_MAX or decoded["yearMin"] < YEAR_OFFSET:
        failures.append(f"سنة خارج المدى: {decoded['yearMin']}..{decoded['yearMax']}")
    non_zero = sum(1 for count in decoded["counts"] if count > 0)
    if non_zero != limits["wellCount"]:
        failures.append(f"آبار بلا قراءات: {limits['wellCount'] - non_zero}")
    recent = [index for index, year in enumerate(decoded["latest"]) if year >= 2010]
    if len(recent) != limits["recentWellCount"]:
        failures.append(
            f"عدد الآبار الحديثة من المصفوفات {len(recent)} لا يساوي recentWellCount "
            f"{limits['recentWellCount']}"
        )
    return failures
