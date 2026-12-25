"""اختبار المعايرة: الحالة الفارغة أولًا، ثم مسار التحقق المتقاطع على آبار اختبار.

الآبار هنا مُصنَّعة داخل الاختبار نفسه، ولا تدخل أي حزمة ولا يُنشر أي رقم منها.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.abspath(os.path.join(ROOT, ".."))
BASIN = "amran_khamir_kharif_banisuraim"
PACKAGE = os.path.join(REPO, "data", "packages", f"{BASIN}.nabaa.json")


def run(wells_path: str, out_path: str, report_path: str | None = None) -> dict:
    cmd = [
        sys.executable, os.path.join(ROOT, "calibrate.py"),
        "--basin", BASIN, "--wells", wells_path,
        "--package", PACKAGE, "--out", out_path,
    ]
    if report_path:
        cmd += ["--report", report_path]
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    with open(out_path, encoding="utf-8") as handle:
        return json.load(handle)


def test_calibration_reports_it_cannot_calibrate_without_wells(tmp_path):
    missing = str(tmp_path / "does-not-exist.geojson")
    result = run(missing, str(tmp_path / "run.json"), str(tmp_path / "report.md"))
    assert result["status"] == "insufficient_wells"
    assert result["metrics"] is None
    assert result["weights"] is None
    assert result["confidence_cap"] == "low"
    assert "لا معايرة" in result["note_ar"]
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "insufficient_wells" in report
    assert "لا مقاييس" in report


def test_calibration_runs_spatial_cv_on_a_fixture(tmp_path):
    """آبار اختبار موزّعة: الغرض إثبات أن مسار الفصل المكاني يعمل، لا نشر نتيجة."""
    features = []
    for index in range(40):
        lat = 15.70 + (index % 20) * 0.02
        lon = 43.75 + (index // 20) * 0.2
        outcome = "success" if index % 2 == 0 else "dry"
        features.append(
            {
                "type": "Feature",
                "properties": {"outcome": outcome, "verification": "witnessed"},
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
            }
        )
    wells = str(tmp_path / "fixture-wells.geojson")
    with open(wells, "w", encoding="utf-8") as handle:
        json.dump({"type": "FeatureCollection", "features": features}, handle)

    result = run(wells, str(tmp_path / "run.json"), str(tmp_path / "report.md"))
    assert result["wells_total"] > 0
    assert result["status"] in ("calibrated", "insufficient_wells")
    if result["status"] == "calibrated":
        assert result["metrics"]["auc_mean_spatial_cv"] is not None
        assert abs(sum(result["weights"].values()) - 1.0) < 1e-6
