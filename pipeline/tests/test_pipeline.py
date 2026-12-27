"""اختبار الخط على شبكة ارتفاع صغيرة مُصنَّعة في الاختبار نفسه (fixture)، لا بيانات مزعومة."""

from __future__ import annotations

import gzip
import json
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nabaa_pipeline.derive import (  # noqa: E402
    Window,
    local_relief,
    mean_elevation,
    potential_from_terrain,
    slope_degrees,
    terrain_hazard,
)
from nabaa_pipeline.hgt import SIZE_3ARCSEC, read_hgt  # noqa: E402
from nabaa_pipeline.package import build_package, validate_package, write_package  # noqa: E402

TILE = "N15E044"


def _fixture_hgt(path: str) -> str:
    """منحدر صناعي بسيط: يزيد مترًا واحدًا لكل عمود شرقًا، في شبكة 3 ثوانٍ قوسية."""
    size = SIZE_3ARCSEC
    values = []
    for _row in range(size):
        for col in range(size):
            values.append(1000 + col)
    raw = struct.pack(f">{size * size}h", *values)
    with gzip.open(path, "wb") as handle:
        handle.write(raw)
    return path


def _payload(win: Window, elev, slope, relief, potential, hazard) -> dict:
    return {
        "schemaVersion": 1,
        "packageVersion": "test",
        "regionId": "ye-test-01",
        "regionNameAr": "منطقة اختبار",
        "system": "volcanic-highlands",
        "bbox": {"west": win.west, "south": win.south, "east": win.east, "north": win.north},
        "grid": {"width": win.width, "height": win.height, "cellSizeDeg": win.cell_size_deg},
        "layers": [
            {"key": "potential", "labelAr": "أولوية", "kind": "potential",
             "source": "fixture", "sourceDate": "2026-12-25",
             "nativeResolutionDeg": win.cell_size_deg, "values": potential},
            {"key": "geology", "labelAr": "جيولوجيا", "kind": "factor",
             "source": "fixture", "sourceDate": "2026-12-25",
             "nativeResolutionDeg": win.cell_size_deg, "values": potential},
            {"key": "slope", "labelAr": "انحدار", "kind": "factor",
             "source": "fixture", "sourceDate": "2026-12-25",
             "nativeResolutionDeg": win.cell_size_deg, "values": slope},
            {"key": "relief", "labelAr": "فرق", "kind": "factor",
             "source": "fixture", "sourceDate": "2026-12-25",
             "nativeResolutionDeg": win.cell_size_deg, "values": relief},
            {"key": "terrain-hazard", "labelAr": "حجب", "kind": "mask",
             "source": "fixture", "sourceDate": "2026-12-25",
             "nativeResolutionDeg": win.cell_size_deg, "values": hazard},
        ],
        "weights": [{"key": "slope", "weight": 0.65}, {"key": "relief", "weight": 0.35}],
        "wellBaseline": {"count": 0, "source": "لا سجل"},
        "calibration": {"calibrated": False, "sampleSize": 0},
        "subsidence": {"sourceAr": "لا بيانات", "periodAr": "—",
                       "maxRateCmPerYear": 0, "severeThresholdCmPerYear": 2},
        "permitNotice": {"textAr": "—", "maxUnlicensedDepthM": 60, "oneTimeDeepeningM": 20},
        "sample": False,
        "builtAt": "2026-12-25T00:00:00Z",
    }


def test_pipeline_builds_a_valid_package(tmp_path):
    dem = _fixture_hgt(str(tmp_path / "N15E044.hgt.gz"))
    grid = read_hgt(dem, tile=TILE)
    assert grid.size == SIZE_3ARCSEC

    win = Window(west=44.10, south=15.30, east=44.30, north=15.50, width=20, height=20)
    elev = mean_elevation(grid, win)
    slope = slope_degrees(elev, win)
    relief = local_relief(elev, win)
    potential = potential_from_terrain(slope, relief)
    hazard = terrain_hazard(slope)

    assert len(elev) == win.width * win.height
    assert min(elev) < max(elev), "النافذة يجب أن تحتوي تدرجًا ارتفاعيًا"
    assert all(0 <= p <= 100 for p in potential)
    assert set(hazard) <= {0, 1, 2}

    package = build_package(_payload(win, elev, slope, relief, potential, hazard))
    assert validate_package(package) == []
    assert len(package["checksum"]) == 64

    path = str(tmp_path / "out.nabaa.json")
    write_package(package, path)
    with open(path, encoding="utf-8") as handle:
        on_disk = json.load(handle)
    assert on_disk["checksum"] == package["checksum"]
    assert validate_package(on_disk) == []


def test_package_validation_rejects_tampered_payload(tmp_path):
    dem = _fixture_hgt(str(tmp_path / "N15E044.hgt.gz"))
    grid = read_hgt(dem, tile=TILE)
    win = Window(west=44.10, south=15.30, east=44.30, north=15.50, width=10, height=10)
    elev = mean_elevation(grid, win)
    slope = slope_degrees(elev, win)
    relief = local_relief(elev, win)
    package = build_package(
        _payload(win, elev, slope, relief, potential_from_terrain(slope, relief), terrain_hazard(slope))
    )
    package["payload"]["regionNameAr"] = "اسم آخر"
    errors = validate_package(package)
    assert any("التجزئة" in error for error in errors)


# ---------------------------------------------------------------------------
# حارس الشبكة: الحزمة لا تدّعي أرضًا لا تحملها.
# ---------------------------------------------------------------------------
def _grid_payload(width, height, cell, bbox, coverage=None):
    payload = {
        "schemaVersion": 1,
        "packageVersion": "test",
        "regionId": "test-region",
        "regionNameAr": "منطقة اختبار",
        "system": "volcanic-highlands",
        "bbox": bbox,
        "grid": {"width": width, "height": height, "cellSizeDeg": cell},
        "layers": [
            {"key": "potential", "labelAr": "أ", "kind": "potential",
             "source": "اختبار", "sourceDate": "2026-12-26",
             "nativeResolutionDeg": cell, "values": [1] * (width * height)},
            {"key": "geology", "labelAr": "ج", "kind": "factor",
             "source": "اختبار", "sourceDate": "2026-12-26",
             "nativeResolutionDeg": cell, "values": [1] * (width * height)},
            {"key": "mask", "labelAr": "ب", "kind": "mask",
             "source": "اختبار", "sourceDate": "2026-12-26",
             "nativeResolutionDeg": cell, "values": [0] * (width * height)},
        ],
        "weights": [],
        "wellBaseline": {"count": 0, "source": "لا شيء"},
        "calibration": {"calibrated": False, "sampleSize": 0},
        "subsidence": {"sourceAr": "—", "periodAr": "—",
                       "maxRateCmPerYear": 0, "severeThresholdCmPerYear": 2},
        "permitNotice": {"textAr": "—", "maxUnlicensedDepthM": 60, "oneTimeDeepeningM": 20},
        "sample": False,
        "builtAt": "2026-12-26T00:00:00Z",
    }
    if coverage is not None:
        payload["coverage"] = coverage
    return payload


def test_grid_matching_bbox_passes():
    payload = _grid_payload(10, 8, 0.001, {"west": 44.0, "south": 15.0, "east": 44.010, "north": 15.008})
    assert validate_package(build_package(payload)) == []


def test_grid_shorter_than_bbox_is_rejected():
    """الصف الناقص: 8 صفوف تعلن 8.5 خلية. هذه حزمة عمران بالضبط."""
    cell = 0.0014981273408239647
    bbox = {"west": 43.75, "south": 15.65, "east": 43.75 + 233 * cell,
            "north": 15.65 + 232.75 * cell}
    payload = _grid_payload(233, 232, cell, bbox)
    errors = validate_package(build_package(payload))
    assert any("ارتفاع الشبكة" in error and "خلية" in error for error in errors)


def test_grid_wider_than_bbox_is_rejected():
    payload = _grid_payload(10, 10, 0.001, {"west": 44.0, "south": 15.0, "east": 44.0095, "north": 15.010})
    assert any("عرض الشبكة" in error for error in validate_package(build_package(payload)))


def test_coverage_must_match_the_grid():
    bbox = {"west": 44.0, "south": 15.0, "east": 44.010, "north": 15.010}
    coverage = {"west": 44.0, "south": 15.0, "east": 44.010, "north": 15.0105}
    payload = _grid_payload(10, 10, 0.001, bbox, coverage)
    assert any("نطاق العمل" in error for error in validate_package(build_package(payload)))
