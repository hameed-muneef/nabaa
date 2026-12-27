"""كل حارس في البناء يجب أن يُثبت أنه يفشل، لا أنه يمرّ.

حارس لم يُشغَّل على نسخة مكسورة هو حارس لا يُعرف أنه يعمل. هذا الملف يبني حزمة
صغيرة صالحة، ثم يكسرها عمدًا مرة بعد مرة، ويتأكد أن كل كسر يُرفض بالسبب المتوقع.
الحزمة الصالحة تُفحص أولًا: لو مرّت نسخة مكسورة بلا خطأ، يسقط الاختبار باسم الكسر.
"""

from __future__ import annotations

import copy
import glob
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nabaa_pipeline.package import build_package, validate_package  # noqa: E402

FACTORS = ["rainfall", "seasonality", "elevation", "slope", "lineament_density", "rock"]
CELL = 0.0015
WIDTH, HEIGHT = 4, 4
WEST, SOUTH = 44.0, 15.0


def good_payload() -> dict:
    east = WEST + WIDTH * CELL
    north = SOUTH + HEIGHT * CELL
    points = [
        {"id": "w1", "lat": SOUTH + 0.002, "lon": WEST + 0.002, "wellType": "dug",
         "status": "dry", "statusSource": "WEC 2004"},
        {"id": "w2", "lat": SOUTH + 0.003, "lon": WEST + 0.003, "wellType": "dug",
         "status": "operating", "statusSource": "WEC 2004"},
        {"id": "w3", "lat": SOUTH + 0.004, "lon": WEST + 0.004, "wellType": "dug",
         "status": "dry", "statusSource": "WEC 2004"},
    ]
    layers = []
    for key, kind, native in (
        ("potential", "potential", 0.005),
        ("geology", "factor", CELL),
        ("slope", "factor", CELL),
        ("terrain-hazard", "mask", CELL),
    ):
        layers.append(
            {
                "key": key,
                "labelAr": "طبقة",
                "kind": kind,
                "source": "مصدر",
                "sourceDate": "2026-12-27",
                "gaps": "فجوة معلنة",
                "nativeResolutionDeg": native,
                "values": [0] * (WIDTH * HEIGHT),
            }
        )
    return {
        "schemaVersion": 1,
        "packageVersion": "test",
        "regionId": "test-region",
        "regionNameAr": "منطقة اختبار",
        "system": "volcanic-highlands",
        "bbox": {"west": WEST, "south": SOUTH, "east": east, "north": north},
        "grid": {"width": WIDTH, "height": HEIGHT, "cellSizeDeg": CELL},
        "layers": layers,
        "score": {
            "instrument": "refit_logistic",
            "provenance": {
                "kind": "six-factor-refit",
                "factors": FACTORS,
                "weights": {name: -0.5 for name in FACTORS},
                "intercept": 1.2,
                "standardisation": {
                    "order": FACTORS,
                    "mean": {name: 0.0 for name in FACTORS},
                    "sd": {name: 1.0 for name in FACTORS},
                    "units": {name: "unit" for name in FACTORS},
                    "note": "المدخلات معيارية",
                },
                "note": "سطح النموذج",
            },
            "values": {"unit": "rank-index-0-100", "higherIsBetter": True, "notProbability": True},
            "coverage": {
                "cells": WIDTH * HEIGHT,
                "missingCells": 0,
                "missingShare": 0,
                "nativeResolutionDeg": 0.005,
                "resampling": "bilinear",
                "crs": "EPSG:4326",
            },
            "rankCuts": [33.3, 66.7],
            "caveat": "مدخل ترتيب، ليس نسبة",
            "source": "النموذج",
            "sourceDate": "2026-12-27",
        },
        "weights": [],
        "wellBaseline": {"count": 3, "source": "السجل", "note": "ملاحظة"},
        "wells": {
            "count": 3,
            "resolvedCount": 3,
            "resolvedStatuses": ["dry", "operating"],
            "wellTypes": ["dug"],
            "typeCounts": {"dug": 3},
            "statusCounts": {"dry": 2, "operating": 1, "abandoned": 0,
                             "intermittent": 0, "blank": 0},
            "byType": {
                "dug": {
                    "count": 3,
                    "statusCounts": {"dry": 2, "operating": 1, "abandoned": 0,
                                     "intermittent": 0, "blank": 0},
                    "depthBins": {"lt100": 3, "100-200": 0, "200-400": 0, "gt400": 0},
                    "depthUnbinned": 0,
                    "statusByDepth": {
                        "dry": {"lt100": 2, "100-200": 0, "200-400": 0, "gt400": 0},
                        "operating": {"lt100": 1, "100-200": 0, "200-400": 0, "gt400": 0},
                        "abandoned": {"lt100": 0, "100-200": 0, "200-400": 0, "gt400": 0},
                        "intermittent": {"lt100": 0, "100-200": 0, "200-400": 0, "gt400": 0},
                        "blank": {"lt100": 0, "100-200": 0, "200-400": 0, "gt400": 0},
                    },
                    "statusByDepthUnbinned": {"dry": 0, "operating": 0, "abandoned": 0,
                                              "intermittent": 0, "blank": 0},
                }
            },
            "depthBins": ["lt100", "100-200", "200-400", "gt400"],
            "pointFields": ["lat", "lon", "wellType", "status", "depthClass", "statusSource"],
            "codeTables": {
                "wellTypes": ["dug", "bore", "dug_bore", "monitoring", "other"],
                "statuses": ["dry", "operating", "abandoned", "intermittent", "blank"],
                "depthClasses": ["lt100", "100-200", "200-400", "gt400"],
                "statusSources": ["WEC 2004"],
            },
            "source": "السجل",
            "sourceDate": "2026-12-27",
            "bbox": {"west": WEST, "south": SOUTH, "east": east, "north": north},
            "rowsInSourceFile": 10,
            "selection": {"outside": 1},
            "gaps": "فجوة معلنة. سطح الدرجة: 0 خلية بلا قيمة.",
            # lat, lon, wellType, status, depthClass, statusSource
            "points": [
                [SOUTH + 0.002, WEST + 0.002, 0, 0, 0, 0],
                [SOUTH + 0.003, WEST + 0.003, 0, 1, 0, 0],
                [SOUTH + 0.004, WEST + 0.004, 0, 0, 0, 0],
            ],
        },
        "calibration": {"calibrated": False, "sampleSize": 0},
        "subsidence": {"sourceAr": "لا", "periodAr": "—", "maxRateCmPerYear": 0,
                       "severeThresholdCmPerYear": 2},
        "permitNotice": {"textAr": "إذن", "maxUnlicensedDepthM": 60, "oneTimeDeepeningM": 20},
        "sample": False,
        "builtAt": "2026-12-27T00:00:00Z",
    }


def broken(mutate) -> list[str]:
    payload = copy.deepcopy(good_payload())
    mutate(payload)
    return validate_package(build_package(payload))


def test_good_package_passes():
    """الأساس: النسخة السليمة تُقبل، وإلا لم يكن رفض غيرها معناه شيئًا."""
    assert validate_package(build_package(good_payload())) == []


CASES = {
    "wells count": (lambda p: p["wells"].__setitem__("count", 4), "عدد نقاط مخالف"),
    "well outside bbox": (lambda p: p["wells"]["points"][0].__setitem__(1, 43.0), "خارج الحدود"),
    "type code out of range": (lambda p: p["wells"]["points"][0].__setitem__(2, 99), "رمز نوع"),
    "status code out of range": (lambda p: p["wells"]["points"][0].__setitem__(3, 99), "رمز حالة"),
    "depth code out of range": (lambda p: p["wells"]["points"][0].__setitem__(4, 99), "رمز عمق"),
    "source code out of range": (lambda p: p["wells"]["points"][0].__setitem__(5, 99), "رمز مصدر"),
    "pointFields order": (
        lambda p: p["wells"].__setitem__("pointFields", ["lon", "lat", "wellType", "status",
                                                         "depthClass", "statusSource"]),
        "ترتيب حقول غير معروف",
    ),
    "baseline vs resolved": (lambda p: p["wellBaseline"].__setitem__("count", 9), "لا يساوي عدد النقاط"),
    "statusCounts mismatch": (
        lambda p: p["wells"].__setitem__("statusCounts",
                                         {"dry": 1, "operating": 2, "abandoned": 0,
                                          "intermittent": 0, "blank": 0}),
        "عدّ الحالات",
    ),
    "typeCounts mismatch": (lambda p: p["wells"].__setitem__("typeCounts", {"dug": 2}),
                            "عدّ الأنواع"),
    "depth bins do not add up": (
        lambda p: p["wells"]["byType"]["dug"].__setitem__("depthBins",
                                                          {"lt100": 1, "100-200": 0,
                                                           "200-400": 0, "gt400": 0}),
        "تبويبات عمق",
    ),
    "no score layer": (lambda p: p.pop("score"), "بلا سطح درجة"),
    "score instrument": (lambda p: p["score"].__setitem__("instrument", ""), "أداة قياس"),
    "score weights vs factors": (
        lambda p: p["score"]["provenance"]["weights"].pop("rock"),
        "لا تطابق قائمة عواصله" if False else "لا تطابق قائمة عوامله",
    ),
    "score standardisation": (
        lambda p: p["score"]["provenance"].pop("standardisation"),
        "تعيير مدخلاته",
    ),
    "score unit": (
        lambda p: p["score"]["values"].__setitem__("unit", "probability"),
        "وحدة قيمة",
    ),
    "score nodata": (
        lambda p: p["score"]["coverage"].update({"missingCells": 8, "missingShare": 0.5}),
        "سطح الدرجة ناقص",
    ),
    "score resampling": (
        lambda p: p["score"]["coverage"].pop("resampling"),
        "أُعيدت معاينته",
    ),
    "score rank cuts": (lambda p: p["score"].__setitem__("rankCuts", [60.0, 30.0]), "قطعا الرتبة"),
    "second weights table": (
        lambda p: p.__setitem__("weights", [{"key": "slope", "weight": 0.5}]),
        "جدول أوزان",
    ),
    "layer missing native resolution": (
        lambda p: p["layers"][0].pop("nativeResolutionDeg"),
        "بلا دقة أصلية",
    ),
    "layer finer than grid": (
        lambda p: p["layers"][1].__setitem__("nativeResolutionDeg", CELL / 4),
        "أدق من شبكة الحزمة",
    ),
    "layer the engine requires is missing": (
        lambda p: p["layers"].pop(1),
        "بلا طبقة «geology»",
    ),
    "potential layer missing": (
        lambda p: p["layers"].pop(0),
        "بلا طبقة «potential»",
    ),
    "layer value count": (
        lambda p: p["layers"][0]["values"].pop(),
        "بعدد خلايا مخالف",
    ),
    "gaps line silent about score": (
        lambda p: p["wells"].__setitem__("gaps", "فجوة بلا ذكر السطح"),
        "سطر الفجوات",
    ),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_every_guard_fires(name: str):
    mutate, marker = CASES[name]
    errors = broken(mutate)
    assert errors, f"الحارس لم يرفض الكسر: {name}"
    assert any(marker in error for error in errors), f"{name}: {errors}"


def _with_rock(payload: dict) -> dict:
    payload["layers"].insert(
        1,
        {
            "key": "rock-class",
            "labelAr": "المجموعة الصخرية",
            "kind": "factor",
            "classKind": "lithological-group",
            "source": "GLiM",
            "sourceDate": "2012-09-12",
            "gaps": "مجموعة ليثولوجية لا تكوين",
            "nativeResolutionDeg": 0.005,
            "values": [8, 8, 10, 12] * 4,
        },
    )
    payload["rockClasses"] = {
        "8": {"class": "sm", "nameAr": "صخور رسوبية مختلطة"},
        "10": {"class": "su", "nameAr": "رواسب غير متمماسكة"},
        "12": {"class": "vb", "nameAr": "صخور بركانية قاعدية"},
    }
    return payload


ROCK_CASES = {
    "rock code outside mapping": (
        lambda p: _with_rock(p)["layers"][1]["values"].__setitem__(0, 99),
        "رموز خارج التربيط",
    ),
    "rock layer without classKind": (
        lambda p: _with_rock(p)["layers"][1].pop("classKind"),
        "مجموعة ليثولوجية",
    ),
    "rock layer without mapping": (
        lambda p: _with_rock(p).pop("rockClasses"),
        "بلا تربيط أصناف",
    ),
    "rock value not integer": (
        lambda p: _with_rock(p)["layers"][1]["values"].__setitem__(0, 8.5),
        "أعداد صحيحة",
    ),
}


@pytest.mark.parametrize("name", sorted(ROCK_CASES))
def test_rock_guards_fire(name: str):
    mutate, marker = ROCK_CASES[name]
    errors = broken(mutate)
    assert any(marker in error for error in errors), f"{name}: {errors}"


def test_shipped_packages_rock_classes_cover_their_codes():
    """كل حزمة مشحونة فيها rock-class: كل رمز في طبقتها له اسم في تربيطها."""
    folder = os.path.join(os.path.dirname(__file__), "..", "..", "public", "packages")
    checked = 0
    for path in sorted(glob.glob(os.path.join(folder, "*.nabaa.json"))):
        with open(path, encoding="utf-8") as handle:
            payload = json.load(handle)["payload"]
        layer = next((item for item in payload["layers"] if item["key"] == "rock-class"), None)
        if layer is None:
            continue
        checked += 1
        classes = payload.get("rockClasses") or {}
        missing = sorted({str(value) for value in layer["values"]} - set(classes))
        assert not missing, f"{os.path.basename(path)}: رموز بلا اسم {missing}"
        assert layer["classKind"] == "lithological-group"
        assert layer["nativeResolutionDeg"] == 0.005
    assert checked >= 2, f"فُحصت {checked} حزمة فقط؛ المتوقع حزمتان على الأقل"


def test_tampered_checksum_is_rejected():
    payload = good_payload()
    package = build_package(payload)
    payload["regionNameAr"] = "اسم آخر"
    assert any("التجزئة" in error for error in validate_package({"payload": payload,
                                                                 "checksum": package["checksum"]}))


def test_shipped_sanaa_package_has_the_contract_fields():
    """حزمة صنعاء المشحونة تحمل حقول العقد، لا الحزمة المُصنَّعة في الاختبار."""
    path = os.path.join(
        os.path.dirname(__file__), "..", "..", "public", "packages", "sanaa-basin-01.nabaa.json"
    )
    if not os.path.exists(path):
        pytest.skip("حزمة صنعاء غير موجودة بعد")
    with open(path, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    assert payload["wells"]["resolvedCount"] == 5180
    assert payload["wells"]["count"] > 14000
    assert payload["wells"]["byType"]["bore"]["count"] > 6000
    assert payload["score"]["instrument"] == "refit_logistic"
    assert payload["score"]["coverage"]["nativeResolutionDeg"] == 0.005
    assert payload["score"]["provenance"]["standardisation"]["order"] == FACTORS
    by_key = {layer["key"]: layer for layer in payload["layers"]}
    assert by_key["potential"]["nativeResolutionDeg"] == 0.005
    assert by_key["slope"]["nativeResolutionDeg"] == payload["grid"]["cellSizeDeg"]
    assert validate_package(package) == []
