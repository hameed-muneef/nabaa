"""حرّاس ملف الملوحة: التاريخ، والالتفاف، والحدود.

القيم هنا صغيرة ومقصودة: تاريخ لا يُقرأ بالمقلوب، وقيمة توصيل تُرفض بدل أن
تُلتفّ إلى 65,535 وما دونها، وحالة غياب تُعلن لا تُملأ بصفر.
"""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nabaa_pipeline.water_quality import EC_MAX_UINT16, aggregate, encode, parse_date  # noqa: E402


def row(nr: str, date: str, ec: object, lat: float = 15.35, lon: float = 44.2) -> dict:
    return {
        "NR": nr,
        "DATE": date,
        "LATITUDE": str(lat),
        "LONGITUDE": str(lon),
        "Electrical_Conductivity__uS_cm_": ec,
    }


def test_date_is_day_first_not_month_first() -> None:
    # 25 لا تصلح شهرًا: قراءة التاريخ شهرًا أولًا تُنتج تاريخًا غير موجود.
    assert parse_date("25/11/2007") == (2007, 11)
    assert parse_date("6/01/2008") == (2008, 1)
    assert parse_date("1/12/2014") == (2014, 12)


@pytest.mark.parametrize(
    "text",
    ["", "not a date", "2007-11-25", "25/11", "25/11/07", "25/13/2007", "25/11/1899", None, 20071125],
)
def test_unreadable_date_drops_the_year(text: object) -> None:
    assert parse_date(text) == (None, None)


def test_reading_without_a_year_is_dropped_not_guessed() -> None:
    result = aggregate([row("1", "25/11/2007", 1200), row("1", "??", 1300)])
    assert result["readings"] == [(0, 1200, 2007)]
    assert result["droppedNoYear"] == 1


def test_reading_above_uint16_stops_the_build() -> None:
    with pytest.raises(SystemExit) as error:
        aggregate([row("1", "25/11/2007", EC_MAX_UINT16 + 1)])
    assert "uint16" in str(error.value)


def test_reading_at_the_uint16_edge_is_kept_whole() -> None:
    result = aggregate([row("1", "25/11/2007", EC_MAX_UINT16)])
    assert result["readings"] == [(0, EC_MAX_UINT16, 2007)]


def test_a_well_without_readings_does_not_appear() -> None:
    # صف بلا توصيل ليس بئرًا بصفر: يُسقط ويُعلن.
    result = aggregate([row("1", "25/11/2007", None), row("2", "25/11/2007", 900)])
    assert [well["index"] for well in result["wells"]] == [0]
    assert result["droppedNoEc"] == 1


def test_a_well_on_one_value_is_dropped_and_declared() -> None:
    # بئر بقراءتين متطابقتين ليس قياسًا: يُسقط ويُعدّ، ولا يُوزن مرتين.
    result = aggregate([row("1", "25/11/2007", 6000), row("1", "1/01/2009", 6000)])
    assert result["wells"] == []
    assert result["readings"] == []
    assert result["constant"] == {"wells": 1, "readings": 2, "values": [6000], "ids": ["1"]}


def test_a_well_that_moves_is_kept() -> None:
    result = aggregate([row("1", "25/11/2007", 6000), row("1", "1/01/2009", 5900)])
    assert len(result["wells"]) == 1
    assert result["constant"]["wells"] == 0


def test_a_single_reading_is_not_called_constant() -> None:
    result = aggregate([row("1", "25/11/2007", 6000)])
    assert len(result["wells"]) == 1
    assert result["constant"]["wells"] == 0


def test_encoded_file_carries_one_well_and_its_reading() -> None:
    payload = encode(aggregate([row("7", "25/11/2007", 1200)]))
    assert payload["limits"]["wellCount"] == 1
    assert payload["limits"]["readingCount"] == 1
    assert payload["readingFields"] == ["wellIndex", "ec", "yearOffset1900"]
    assert payload["dropped"]["noEc"] == 0
    assert payload["dropped"]["noYear"] == 0
    assert payload["dropped"]["constantWells"]["wells"] == 0
