"""الملف المشحون ومانيفسته: بصمة واحدة، وإحصاء مسمّى، وحدود تغطية معلنة.

المانيفست لا يُحرَّر بيد، والاختبار يقارن بصمته ببصمة الملف المشحون: أي انحراف
بينهما يسقط هنا بدل أن يُشحن رقم لا يقابل ملفه.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from nabaa_pipeline.water_quality import check_decode  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..", "..")
NWQ = os.path.join(ROOT, "public", "data", "national-water-quality.nwq.json")
MANIFEST = os.path.join(ROOT, "public", "data", "national-water-quality.manifest.json")
APP = os.path.join(ROOT, "src", "data", "water-quality.ts")


def load() -> tuple[dict, dict, bytes]:
    with open(NWQ, "rb") as handle:
        raw = handle.read()
    with open(MANIFEST, encoding="utf-8") as handle:
        manifest = json.load(handle)
    return json.loads(raw.decode("utf-8")), manifest, raw


def test_manifest_matches_the_shipped_bytes() -> None:
    payload, manifest, raw = load()
    assert manifest["checksum"] == hashlib.sha256(raw).hexdigest()
    assert manifest["bytes"] == len(raw)
    assert manifest["counts"] == payload["limits"]
    assert manifest["dropped"] == payload["dropped"]


def test_counts_are_what_was_measured() -> None:
    payload, _manifest, _raw = load()
    limits = payload["limits"]
    assert limits["wellCount"] == 42_577
    assert limits["readingCount"] == 55_147
    assert limits["medianReadingYear"] == 2005
    assert limits["recentWellCount"] == 1_313
    # المشحون + الثابت المسقَط + بلا توصيل = كل صفوف الطبقة الـ140,419.
    constant = payload["dropped"]["constantWells"]
    assert constant["wells"] == 4 and constant["readings"] == 720
    assert limits["readingCount"] + constant["readings"] + payload["dropped"]["noEc"] == 140_419


def test_the_four_governorates_the_network_never_entered_are_flagged() -> None:
    payload, _manifest, _raw = load()
    flags = payload["governorates"]
    assert "geoBoundaries ADM1" in flags["source"]
    empty = sorted(item["name"] for item in flags["items"] if not item["hasSites"])
    assert empty == [
        "Al Mahrah Governorate",
        "Hajjah Governorate",
        "Shabwah Governorate",
        "Socotra",
    ]
    assert len(flags["items"]) == 22
    assert flags["outside"] == 34


def test_the_statistic_is_named_and_says_what_it_is_not() -> None:
    payload, manifest, _raw = load()
    phrase = (
        "وسيط وسائط الآبار: لكل بئر مراقبة وسيطه هو، ثم وسيط تلك الوسائط. "
        "لا وسيط كل القراءات المجمّعة"
    )
    assert payload["statistic"] == phrase
    assert manifest["statistic"] == phrase
    assert phrase in payload["choice"]


def test_boundaries_are_named_because_two_sets_disagree() -> None:
    payload, _manifest, _raw = load()
    note = payload["notes"]["boundaries"]
    assert "geoBoundaries ADM1" in note
    assert "OCHA ADM1" in note
    assert "لا يطبع اسم محافظة" in note


def test_the_recent_clause_note_carries_the_paired_result_not_the_rise() -> None:
    # 6,000 مقابل 2,740 كان مقارنة غير مزدوجة: بئر واحد بـ333 قراءة حديثة رفعها.
    # الملاحظة المشحونة تحمل الفرق داخل البئر الواحد، وتنفي الاتجاه.
    payload, _manifest, _raw = load()
    note = payload["notes"]["recentClause"]
    assert "أبين" in note
    assert "14 بئرًا" in note
    assert "+75" in note
    assert "ABY_C171" in note
    assert "لا يُقال إن الملوحة ارتفعت" in note
    assert "مأرب" in note and "4 آبار" in note


def test_the_printed_year_is_named_against_the_other_year_statistic() -> None:
    payload, _manifest, _raw = load()
    note = payload["notes"]["yearStatistic"]
    assert "medianLatestYear" in note
    assert "perWellMedianYear" in note
    assert "recentWells" in note


def test_the_suspected_ceiling_is_declared_and_the_well_kept() -> None:
    payload, _manifest, _raw = load()
    note = payload["notes"]["suspectedCeiling"]
    assert "1,232" in note and "1,216" in note
    assert "ABY_C171" in note and "5,030" in note
    assert "لم تُسقط" in note
    # البئر باقٍ في الملف: حذفه كان سيُخفي 736 قراءة من 55,147.
    assert payload["limits"]["readingCount"] == 55_147


def test_the_app_fetches_the_file_the_manifest_describes() -> None:
    _payload, manifest, _raw = load()
    with open(APP, encoding="utf-8") as handle:
        source = handle.read()
    assert f"data/{manifest['file']}" in source
    assert manifest["precache"] is False


def test_the_shipped_file_passes_its_own_decode_checks() -> None:
    payload, _manifest, _raw = load()
    assert check_decode(payload) == []


def test_a_four_byte_read_is_caught() -> None:
    # القراءة الخاطئة التي أنتجت «كلها في مأرب»: أربعة بايتات بدل خمسة، فينزاح
    # كل ما بعدها. الأعداد تبقى معقولة، والفحص يجب أن يسقط.
    payload, _manifest, _raw = load()
    raw = base64.b64decode(payload["arrays"]["readings"])
    squeezed = b"".join(raw[index * 5 : index * 5 + 4] for index in range(len(raw) // 5))
    misread = copy.deepcopy(payload)
    misread["arrays"]["readings"] = base64.b64encode(squeezed).decode("ascii")
    failures = check_decode(misread)
    assert any("خمسة لكل قراءة" in failure for failure in failures)
    assert any("شريحة بئرها" in failure for failure in failures)


def test_a_single_dropped_byte_is_caught() -> None:
    payload, _manifest, _raw = load()
    raw = base64.b64decode(payload["arrays"]["readings"])
    shifted = copy.deepcopy(payload)
    shifted["arrays"]["readings"] = base64.b64encode(raw[1:]).decode("ascii")
    assert check_decode(shifted) != []
