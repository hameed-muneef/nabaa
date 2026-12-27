"""توليد مانيفست الحزمة من الحزمة نفسها.

القاعدة التي يحرسها هذا الملف: **الحزمة هي المصدر، والمانيفست وصف لها**. كل رقم
يستطيع المانيفست أخذه من الحزمة يُكتب من الحزمة في كل توليد، ولا يُحرَّر بيد.
الحقول التي لا تحملها الحزمة (نصّ منهجي، سياق دراسات، تاريخ تغيّر أوزان) تُقرأ
من ملف سياق جانبي `<region>.manifest-context.json`، وهو مدخل لا مخرج: يُكتب مرة
بالتحرير، ولا يحمل أي رقم مشتق.

لماذا: مانيفست عمران كان يقول 267×333 و2.59 ميغابايت وتجزئة لا تطابق شيئًا،
ويُخدم عبر /api/v1/packs/latest. أي عميل يقرأه كان يُخدع، وتصحيح الحد الجنوبي
في الحزمة كان يُلغى لحظة قراءة المانيفست بدلًا منها.
"""

from __future__ import annotations

import json
import os
from typing import Any

DEPTH_BIN_NOTE = (
    "تبويب «أقل من 100 م» دمج لثلاث فئات مسجّلة في السجل: أقل من 30، و30–60، وأقل "
    "من 100 (5 و1 و212 بئرًا على مستوى البلد). التسمية تصف دمجًا لا فئة واحدة، "
    "فمن يطبع الفئات المفردة لاحقًا لن يطابق هذا الرقم."
)

DERIVED_NOTE = (
    "هذا المانيفست مولَّد من الحزمة. لا تُحرّره بيد: أي رقم فيه يأتي من الحزمة، "
    "والحقول المنهجية تأتي من <region>.manifest-context.json."
)

# ترتيب المفاتيح في الملف الناتج: ثابت كي لا يتغيّر الفرق بين توليدين بلا سبب.
KEY_ORDER = (
    "manifest_note",
    "region_id",
    "region_name_ar",
    "schema_version",
    "package_version",
    "built_at",
    "checksum",
    "bytes",
    "bbox",
    "grid",
    "districts",
    "time_window",
    "calibration_status",
    "cv_metrics",
    "confidence_cap",
    "wells",
    "score",
    "scoreInstrument",
    "scoreWeights",
    "scoreStandardisation",
    "scoreNativeResolution",
    "packageCellSize",
    "resampleMethod",
    "scoreCaveat",
    "rockClasses",
    "elevation",
    "layers",
    "structure",
    "insar",
    "context",
    "not_built",
    "wells_reference",
    "calibration_methods",
    "weights",
    "weight_changes",
    "weights_note",
)

LAYER_KEY_ORDER = (
    "key",
    "label_ar",
    "kind",
    "source",
    "data_freshness_date",
    "resolution_m",
    "gaps",
    "normalised",
    "empty_cells_filled",
)

# ما يُحسب من الحزمة ولا يُقرأ من السياق أبدًا.
STRICTLY_DERIVED = (
    "region_id",
    "region_name_ar",
    "schema_version",
    "package_version",
    "built_at",
    "checksum",
    "bytes",
    "bbox",
    "grid",
    "weights",
    "calibration_status",
    "confidence_cap",
)

# كتلتان تحملان رقمًا مشتقًا ونصًّا منهجيًا معًا، فيُسمح بالجزء المنهجي وحده.
ALLOWED_WELLS_KEYS = ("verified", "with_outcome", "note")
ALLOWED_LAYER_KEYS = ("key", "resolution_m", "normalised", "empty_cells_filled", "gaps")


def calibration_status(payload: dict[str, Any]) -> str:
    calibration = payload.get("calibration") or {}
    baseline = payload.get("wellBaseline") or {}
    if calibration.get("calibrated") is True:
        return "calibrated"
    if int(baseline.get("count") or 0) > 0:
        return "insufficient_wells"
    return "uncalibrated"


def context_path_for(package_path: str) -> str:
    base = package_path[: -len(".nabaa.json")] if package_path.endswith(".nabaa.json") else package_path
    return f"{base}.manifest-context.json"


def manifest_path_for(package_path: str) -> str:
    base = package_path[: -len(".nabaa.json")] if package_path.endswith(".nabaa.json") else package_path
    return f"{base}.manifest.json"


def load_context(package_path: str, context_path: str | None = None) -> dict[str, Any]:
    path = context_path or context_path_for(package_path)
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as handle:
        context = json.load(handle)
    leaked = [key for key in STRICTLY_DERIVED if key in context]
    if leaked:
        # رقم مشتق في ملف السياق يعني مصدرًا ثانيًا للحقيقة. يُرفض بدل أن يُتجاهل.
        raise ValueError(
            f"ملف السياق {os.path.basename(path)} يحمل حقولًا تُشتق من الحزمة: "
            f"{', '.join(leaked)}. احذفها، فالحزمة هي مصدرها."
        )
    extra_wells = [key for key in (context.get("wells") or {}) if key not in ALLOWED_WELLS_KEYS]
    if extra_wells:
        raise ValueError(
            f"ملف السياق يحمل حقول آبار تُشتق من الحزمة: {', '.join(extra_wells)}."
        )
    for entry in context.get("layers", []):
        extra = [key for key in entry if key not in ALLOWED_LAYER_KEYS]
        if extra:
            raise ValueError(
                f"ملف السياق يحمل حقول طبقة تُشتق من الحزمة: {', '.join(extra)} "
                f"(الطبقة {entry.get('key')})."
            )
    return context


def build_manifest(package_path: str, context_path: str | None = None) -> dict[str, Any]:
    """يبني المانيفست: كل رقم من الحزمة، والنص المنهجي من السياق."""
    with open(package_path, encoding="utf-8") as handle:
        package = json.load(handle)
    payload = package["payload"]
    context = load_context(package_path, context_path)

    baseline = payload.get("wellBaseline") or {}
    reference = payload.get("wellsReference") or {}
    status = calibration_status(payload)

    layer_context = {entry.get("key"): entry for entry in context.get("layers", []) if isinstance(entry, dict)}
    layers = []
    for layer in payload.get("layers", []):
        extra = layer_context.get(layer["key"], {})
        merged = {
            "key": layer["key"],
            "label_ar": layer.get("labelAr", ""),
            "kind": layer.get("kind", ""),
            "source": layer.get("source", ""),
            "data_freshness_date": layer.get("sourceDate", ""),
            "resolution_m": extra.get("resolution_m"),
            "gaps": layer.get("gaps") or extra.get("gaps"),
            "normalised": extra.get("normalised"),
            "empty_cells_filled": extra.get("empty_cells_filled"),
        }
        layers.append({key: merged[key] for key in LAYER_KEY_ORDER if key in merged})

    curated_wells = context.get("wells") or {}
    wells = {
        "total": int(baseline.get("count") or 0),
        "verified": int(curated_wells.get("verified") or 0),
        "with_outcome": int(curated_wells.get("with_outcome") or 0),
        "reference_total": int(reference.get("count") or 0),
        "reference_with_water_level": int(reference.get("withWaterLevel") or 0),
    }
    if curated_wells.get("note"):
        wells["note"] = curated_wells["note"]
    block = payload.get("wells")
    if isinstance(block, dict):
        # أرقام الكتلة تُنسخ كما هي: المانيفست لا يعيد حسابها ولا يفسّرها.
        # total هو عدد النقاط المسجّلة، وresolved هو ما له حالة محلولة.
        wells["total"] = int(block.get("count") or 0)
        wells["resolved"] = int(block.get("resolvedCount") or 0)
        wells["resolved_statuses"] = list(block.get("resolvedStatuses") or [])
        wells["status_counts"] = dict(block.get("statusCounts") or {})
        wells["type_counts"] = dict(block.get("typeCounts") or {})
        wells["source"] = block.get("source")
        wells["source_date"] = block.get("sourceDate")
        wells["rows_in_source_file"] = block.get("rowsInSourceFile")
        wells["by_type"] = dict(block.get("byType") or {})
        wells["depth_bins"] = list(block.get("depthBins") or [])
        wells["depth_source"] = block.get("depthSource")
        wells["depth_bin_note"] = DEPTH_BIN_NOTE
        wells["bore_status_by_depth"] = (block.get("byType") or {}).get("bore", {}).get("statusByDepth")
        wells["bore_status_by_depth_unbinned"] = (
            (block.get("byType") or {}).get("bore", {}).get("statusByDepthUnbinned")
        )

    manifest: dict[str, Any] = {
        "manifest_note": DERIVED_NOTE,
        "region_id": payload["regionId"],
        "region_name_ar": payload["regionNameAr"],
        "schema_version": payload.get("schemaVersion", 1),
        "package_version": payload["packageVersion"],
        "built_at": payload.get("builtAt"),
        "checksum": package["checksum"],
        "bytes": os.path.getsize(package_path),
        "bbox": dict(payload["bbox"]),
        "grid": dict(payload["grid"]),
        "calibration_status": status,
        "cv_metrics": context.get("cv_metrics"),
        "confidence_cap": "medium" if status == "calibrated" else "low",
        "wells": wells,
        "layers": layers,
        "weights": {entry["key"]: entry["weight"] for entry in payload.get("weights", [])},
    }
    elevation_layer = next(
        (layer for layer in payload.get("layers", []) if layer.get("key") == "elevation"), None
    )
    if elevation_layer:
        # الوسيط يُحسب مرة عند البناء: البطاقة تقارن كل قيمة بوسيط المنطقة، وحسابه
        # عند الرسم على 180 ألف خلية عمل لا معنى له في الهاتف.
        values = sorted(elevation_layer["values"])
        middle = len(values) // 2
        median = (
            values[middle]
            if len(values) % 2
            else round((values[middle - 1] + values[middle]) / 2, 1)
        )
        manifest["elevation"] = {
            "medianM": median,
            "minM": values[0],
            "maxM": values[-1],
            "cells": len(values),
            "nativeResolutionDeg": elevation_layer.get("nativeResolutionDeg"),
            "unit": "metres above sea level",
        }
    if payload.get("rockClasses"):
        manifest["rockClasses"] = dict(payload["rockClasses"])
    score = payload.get("score")
    if isinstance(score, dict):
        provenance = score.get("provenance") or {}
        coverage = score.get("coverage") or {}
        # العقد مع البطاقة (CARD_STATES §6): أسماء الحقول كما هي، لا تُعاد تسميتها.
        manifest["scoreInstrument"] = score.get("instrument")
        manifest["scoreWeights"] = {
            "coefficients": dict(provenance.get("weights") or {}),
            "intercept": provenance.get("intercept"),
        }
        manifest["scoreStandardisation"] = provenance.get("standardisation")
        manifest["scoreNativeResolution"] = coverage.get("nativeResolutionDeg")
        manifest["packageCellSize"] = (payload.get("grid") or {}).get("cellSizeDeg")
        manifest["resampleMethod"] = (
            f"{coverage.get('resampling')} from {coverage.get('nativeResolutionDeg')} deg"
        )
        manifest["scoreCaveat"] = score.get("caveat")
        manifest["score"] = {
            "kind": provenance.get("kind"),
            "factors": list(provenance.get("factors") or []),
            "weights": dict(provenance.get("weights") or {}),
            "missing_share": coverage.get("missingShare"),
            "source": score.get("source"),
            "source_date": score.get("sourceDate"),
        }
    for key in ("districts", "time_window", "structure", "insar", "context",
                "not_built", "wells_reference", "calibration_methods",
                "weight_changes", "weights_note"):
        if key in context:
            manifest[key] = context[key]
    return {key: manifest[key] for key in KEY_ORDER if key in manifest}


def write_manifest(package_path: str, out_path: str | None = None,
                   context_path: str | None = None) -> dict[str, Any]:
    manifest = build_manifest(package_path, context_path)
    target = out_path or manifest_path_for(package_path)
    with open(target, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    return manifest


def mismatches(package_path: str, manifest_path: str) -> list[str]:
    """يشرح كل فرق بين المانيفست والحزمة التي يصفها. قائمة فارغة تعني اتفاقًا."""
    with open(package_path, encoding="utf-8") as handle:
        package = json.load(handle)
    with open(manifest_path, encoding="utf-8") as handle:
        manifest = json.load(handle)
    payload = package["payload"]
    grid, bbox = payload["grid"], payload["bbox"]
    problems: list[str] = []

    def compare(label: str, left: Any, right: Any) -> None:
        if left != right:
            problems.append(f"{label}: المانيفست {right!r} والحزمة {left!r}")

    compare("region_id", payload["regionId"], manifest.get("region_id"))
    compare("package_version", payload["packageVersion"], manifest.get("package_version"))
    compare("checksum", package["checksum"], manifest.get("checksum"))
    compare("bytes", os.path.getsize(package_path), manifest.get("bytes"))
    m_grid = manifest.get("grid") or {}
    for field in ("width", "height"):
        compare(f"grid.{field}", grid[field], m_grid.get(field))
    compare("grid.cellSizeDeg", grid["cellSizeDeg"], m_grid.get("cellSizeDeg"))
    m_bbox = manifest.get("bbox") or {}
    for side in ("west", "south", "east", "north"):
        compare(f"bbox.{side}", bbox[side], m_bbox.get(side))
    return problems
