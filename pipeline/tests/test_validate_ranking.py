"""اختبارات حصانة القياس: حساب الاتفاق، ومجال الثقة، وحدّ «لا حكم» على عينة صغيرة."""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from validate_ranking import (  # noqa: E402
    MIN_PAIRS_FOR_A_CLAIM,
    bootstrap_ci,
    concordance,
    load_wells,
    score_at,
)


def test_concordance_perfect_and_inverted():
    perfect = concordance([80, 70], [30, 20])
    assert perfect["pairs"] == 4
    assert perfect["concordance"] == 1.0
    inverted = concordance([10, 20], [30, 40])
    assert inverted["concordance"] == 0.0


def test_ties_count_as_half():
    result = concordance([50], [50])
    assert result["wins"] == 0.5
    assert result["concordance"] == 0.5


def test_no_pairs_means_no_number():
    result = concordance([], [10])
    assert result["pairs"] == 0
    assert result["concordance"] is None


def test_bootstrap_interval_brackets_the_point():
    positives = [70, 72, 75, 68, 71]
    negatives = [40, 45, 50, 38, 42]
    low, high = bootstrap_ci(positives, negatives, rounds=200)
    assert 0.0 <= low <= 1.0 and 0.0 <= high <= 1.0
    assert high >= 0.9


def test_small_sample_threshold_is_explicit():
    assert MIN_PAIRS_FOR_A_CLAIM >= 30


def test_score_at_reads_the_potential_layer():
    payload = {
        "bbox": {"west": 0.0, "south": 0.0, "east": 1.0, "north": 1.0},
        "grid": {"width": 2, "height": 2, "cellSizeDeg": 0.5},
        "layers": [{"key": "potential", "kind": "potential", "values": [10, 20, 30, 40]}],
    }
    assert score_at(payload, 0.75, 0.25) == 10
    assert score_at(payload, 0.25, 0.75) == 40
    assert score_at(payload, 5.0, 5.0) is None


def test_load_wells_keeps_only_known_outcomes(tmp_path):
    path = tmp_path / "staging.json"
    path.write_text(
        '{"contributions": ['
        '{"id": 1, "lat": 15.9, "lon": 44.0, "claimed_outcome": "dry"},'
        '{"id": 2, "lat": 15.9, "lon": 44.0, "claimed_outcome": "unknown"},'
        '{"id": 3, "lat": 15.9, "lon": 44.0, "claimed_outcome": "success"}'
        "]}",
        encoding="utf-8",
    )
    wells = load_wells(str(path))
    assert len(wells) == 2
    assert {well["outcome"] for well in wells} == {"dry", "success"}
