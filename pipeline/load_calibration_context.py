"""يملأ calibrationContext في الحزمة من مسح USGS 1980 (الجدول 5 + الحفر الاختبارية).

قواعد صارمة:
- لا إحداثيات في المصدر، فكل سجل بلا إحداثيين، ولا يدخل أي حساب مكاني.
- الحالة تُقبل فقط حيث نصّ المصدر عليها، أو بقرار صريح من صاحب المشروع مسجَّل هنا.
- «جفت موسميًا» حالة مستقلة عن «جاف»: بئر ينتج في الموسم المطير ويجف في الجاف سلبي أضعف،
  وخلط الحالتين يفسد سجل الفشل الوحيد الذي نملكه.
- الأرقام تحمل مؤهّلاتها: «*» و«Rpt.» و«Trace» و«-» لا تُحوَّل إلى رقم نظيف بصمت.

    python3 pipeline/load_calibration_context.py \
        --table data/wells/usgs-1980-table5.csv \
        --narrative data/wells/usgs-1980-test-holes.csv \
        --package data/packages/amran_khamir_kharif_banisuraim.nabaa.json
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))

from nabaa_pipeline.package import build_package, validate_package, write_package  # noqa: E402

EMPTY = {"", "-", "_", "none", "nan", "—"}

# الحالات المنصوص عليها في المصدر، بلا استنتاج.
STATUS_MAP = {
    "abandoned (stated in remarks)": "abandoned",
    "dry": "dry",
    "abandoned": "abandoned",
    "successful (village supply)": "success",
    "completed (production)": "success",
}

# قرارات صاحب المشروع، 2026-12-25، مسجَّلة بأسبابها.
DECIDED = {
    "47": (
        "dry",
        "أثر ماء فقط، والبئر لم يُطوَّر ولم يُغلف. للحفر ليس مصدر إمداد، فهو فشل. "
        "[trace of water only, borehole not cased or developed]",
    ),
    "Kharif #5": (
        "dry",
        "ماء معلّق فقط، يستنزف سريعًا بالضخ، والغلة المسجلة صفر. [perched water only, "
        "drains rapidly on pumping, recorded yield zero]",
    ),
    "Raydah Middle observation well": (
        "success",
        "بئر مراقبة لا بئر إمداد: وُجد الماء هنا فعلًا، وهي نتيجة موجبة للموقع. "
        "وأبار الإنتاج في الموقع نفسه هُجرت لاحقًا بسبب فقدان سائل الحفر، فلا يُقرأ هذا "
        "كأن بئر إنتاج سينجح هنا. [observation well, not a supply well; production holes "
        "at this site were later abandoned to lost circulation]",
    ),
}

# الثلاثة التي قال المصدر إنها «جافة» وهي تجف موسميًا: 347 و368 و375.
SEASONAL = {"347", "368", "375"}


def number(raw: str | None) -> tuple[float | None, list[str]]:
    """رقم ومؤهّلاته. لا يُرقّى مؤهّل إلى رقم نظيف."""
    if raw is None:
        return None, []
    text = str(raw).strip()
    if text.lower() in EMPTY:
        return None, []
    qualifiers = []
    if "Rpt" in text:
        qualifiers.append("reported")
    if "trace" in text.lower():
        qualifiers.append("trace")
    cleaned = re.sub(r"Rpt\.?", "", text).replace("*", "").strip()
    try:
        return float(cleaned), qualifiers
    except ValueError:
        return None, qualifiers + ["unparsed"]


def clean_year(raw: str | None) -> int | None:
    if raw is None:
        return None
    return int(raw.strip()) if re.fullmatch(r"\d{4}", str(raw).strip()) else None


def build(table_path: str, narrative_path: str) -> tuple[list[dict], list[str]]:
    records: list[dict] = []
    dropped: list[str] = []

    with open(table_path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            well_no = row["well_no"].strip()
            status_raw = (row["status_as_recorded"] or "").strip()
            total_depth, depth_q = number(row["total_depth_raw"])
            water_level, water_q = number(row["depth_to_water_raw"])
            yield_lps, yield_q = number(row["yield_raw"])
            conductivity, _ = number(row["sc_uS_cm"])

            outcome: str | None = None
            note_parts: list[str] = []
            if well_no in SEASONAL:
                outcome = "seasonalDry"
                note_parts.append("جفت موسميًا: تنتج في الموسم المطير وتجف في الجاف، والمصدر قال «dry».")
            elif well_no in DECIDED:
                outcome, reason = DECIDED[well_no]
                note_parts.append(reason)
            elif status_raw in STATUS_MAP:
                outcome = STATUS_MAP[status_raw]
            elif status_raw == "no water recorded" and well_no in {"196", "294", "365"}:
                # ملاحظات هذه الثلاثة تقول «لا ماء» صراحة.
                outcome = "dry"
            elif status_raw:
                note_parts.append(f"[حالة غير مصنَّفة: {status_raw}]")
                dropped.append(f"USGS80-{well_no}: {status_raw}")

            if row["remarks_raw"]:
                note_parts.insert(0, row["remarks_raw"].strip())
            if row["parse_flag"] != "ok":
                note_parts.append(f"[{row['parse_flag']}]")

            records.append(
                {
                    "wellRef": f"USGS80-{well_no}",
                    "localityText": (row["location_owner_text_ocr"] or "").strip() or None,
                    "lat": None,
                    "lon": None,
                    "drilledYear": clean_year(row["age_raw"]),
                    "drilledYearRaw": (row["age_raw"] or "").strip() or None,
                    "totalDepthM": total_depth,
                    "staticLevelM": water_level,
                    "yieldLps": yield_lps,
                    "specificConductanceUScm": conductivity,
                    "outcome": outcome,
                    "statusRaw": status_raw or None,
                    "statusAmbiguous": outcome is None and bool(status_raw),
                    "rockType": (row["aquifer_raw"] or "").strip() or None,
                    "note": " | ".join(part for part in note_parts if part) or None,
                    "qualifiers": sorted(set(depth_q + water_q + yield_q)),
                    "page": row["page"],
                    "recordType": row["record_type"],
                    "parseFlag": row["parse_flag"],
                }
            )

    with open(narrative_path, encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            site = row["site"].strip()
            status_raw = (row["status"] or "").strip()
            depth, depth_q = number(row["total_depth_m"])
            note_parts: list[str] = []
            if site in DECIDED:
                outcome, reason = DECIDED[site]
                note_parts.append(reason)
            else:
                outcome = STATUS_MAP.get(status_raw)
                if outcome is None and status_raw:
                    note_parts.append(f"[حالة غير مصنَّفة: {status_raw}]")
                    dropped.append(f"{site}: {status_raw}")
            if row["note"]:
                note_parts.insert(0, row["note"].strip())
            if row["yield_as_stated"]:
                note_parts.append(f"الغلة كما ذُكرت: {row['yield_as_stated'].strip()}")

            records.append(
                {
                    "wellRef": f"USGS80-{site}".replace(" ", "-"),
                    "localityText": (row["location_as_stated"] or "").strip() or None,
                    "lat": None,
                    "lon": None,
                    "drilledYear": clean_year(row["year"]),
                    "drilledYearRaw": (row["year"] or "").strip() or None,
                    "totalDepthM": depth,
                    "staticLevelM": None,
                    "yieldLps": None,
                    "specificConductanceUScm": None,
                    "outcome": outcome,
                    "statusRaw": status_raw or None,
                    "statusAmbiguous": outcome is None and bool(status_raw),
                    "rockType": None,
                    "note": " | ".join(part for part in note_parts if part) or None,
                    "qualifiers": sorted(set(depth_q)),
                    "page": row["source_page"],
                    "recordType": row["record_type"],
                    "parseFlag": "narrative",
                }
            )

    return records, dropped


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--table", required=True)
    parser.add_argument("--narrative", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--also-public", default=None)
    args = parser.parse_args()

    records, dropped = build(args.table, args.narrative)
    package = json.load(open(args.package, encoding="utf-8"))
    payload = package["payload"]
    section = payload["calibrationContext"]
    section.update(
        {
            "records": len(records),
            "recordsFromTable5": sum(1 for r in records if r["parseFlag"] != "narrative"),
            "recordsFromNarrative": sum(1 for r in records if r["parseFlag"] == "narrative"),
            "withCoordinates": 0,
            "byOutcome": {
                "success": sum(1 for r in records if r["outcome"] == "success"),
                "dry": sum(1 for r in records if r["outcome"] == "dry"),
                "seasonalDry": sum(1 for r in records if r["outcome"] == "seasonalDry"),
                "abandoned": sum(1 for r in records if r["outcome"] == "abandoned"),
                "unknown": sum(1 for r in records if r["outcome"] is None),
            },
            "ambiguousHeld": sum(1 for r in records if r["statusAmbiguous"]),
            "recordsData": records,
        }
    )
    rebuilt = build_package(payload)
    errors = validate_package(rebuilt)
    if errors:
        raise SystemExit("الحزمة لم تجتز التحقق:\n- " + "\n- ".join(errors))
    checksum = write_package(rebuilt, args.package)
    if args.also_public:
        write_package(rebuilt, args.also_public)
    print(
        json.dumps(
            {
                "records": len(records),
                "byOutcome": section["byOutcome"],
                "ambiguousHeld": section["ambiguousHeld"],
                "dropped": dropped,
                "checksum": checksum,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
