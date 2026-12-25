"""طبقة الهبوط: من مخرجات HyP3 ثلاثية الملفات إلى حجب على شبكة الحزمة.

القاعدة المعلنة، وسببها:
  - الخلية تُقرأ فقط إن كانت التغطية ≥ 0.95 (نسبة الأزواج المتماسكة) وسيغما > 0.
  - «تحذير» (1): سرعة ≥ 4 مم/سنة على خط النظر، ≥ 3 سيغما، ومعها 6 من 8 جيران كذلك.
  - «لا تحفر» (2): سرعة ≥ 8 مم/سنة، ≥ 3 سيغما، ومعها 7 من 8 جيران كذلك.
  - ما دون ذلك صفر، ولو كانت السرعة عالية: البقع العريضة في الخريطة غلاف جوي
    وبقايا فكّ طور، لا حركة أرض، فلا تصنع منطقة حمراء.
الإشارة: موجب = بعيدًا عن القمر = هبوط. لا تُقلب.
"""

from __future__ import annotations

import math

import numpy as np
import tifffile
from pyproj import Transformer

# من وسوم الملفات نفسها: نقطة الربط ونصف قطر الخلية.
ORIGIN_X = 326_480.0
ORIGIN_Y = 1_802_720.0
CELL_M = 640.0
EPSG = 32638  # UTM 38N

MIN_COVERAGE = 0.95
WARNING_RATE = 4.0
SEVERE_RATE = 8.0
SIGMA_MULTIPLE = 3.0
WARNING_NEIGHBOURS = 6
SEVERE_NEIGHBOURS = 7
INCIDENCE_DEG = 32.4


def load_triptych(rate_path: str, sigma_path: str, coverage_path: str):
    rate = tifffile.imread(rate_path).astype(float)
    sigma = tifffile.imread(sigma_path).astype(float)
    coverage = tifffile.imread(coverage_path).astype(float)
    if not (rate.shape == sigma.shape == coverage.shape):
        raise ValueError("ملفات الهبوط الثلاثة ليست على نفس الشبكة.")
    return rate, sigma, coverage


def neighbourhood(mask: np.ndarray) -> np.ndarray:
    rows, cols = mask.shape
    padded = np.pad(mask.astype(int), 1)
    counts = np.zeros_like(mask, dtype=int)
    for dr in (0, 1, 2):
        for dc in (0, 1, 2):
            if dr == 1 and dc == 1:
                continue
            counts += padded[dr:dr + rows, dc:dc + cols]
    return counts


def severity_grid(rate: np.ndarray, sigma: np.ndarray, coverage: np.ndarray) -> np.ndarray:
    valid = np.isfinite(rate) & np.isfinite(sigma) & (sigma > 0) & (coverage >= MIN_COVERAGE)
    ratio = np.divide(rate, sigma, out=np.zeros_like(rate), where=valid)
    significant = valid & (ratio >= SIGMA_MULTIPLE)
    severe_core = significant & (rate >= SEVERE_RATE)
    warning_core = significant & (rate >= WARNING_RATE)
    severe = severe_core & (neighbourhood(severe_core) >= SEVERE_NEIGHBOURS)
    warning = warning_core & (neighbourhood(warning_core) >= WARNING_NEIGHBOURS) & ~severe
    grid = np.zeros(rate.shape, dtype=int)
    grid[warning] = 1
    grid[severe] = 2
    return grid


def sample_to_cells(grid: np.ndarray, bbox: dict, width: int, height: int,
                    rate: np.ndarray | None = None):
    """يأخذ لكل خلية حزمة أقرب بكسل InSAR، ويعيد (الخطورة، السرعة، التغطية)."""
    transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{EPSG}", always_xy=True)
    cell_w = (bbox["east"] - bbox["west"]) / width
    cell_h = (bbox["north"] - bbox["south"]) / height
    rows, cols = grid.shape

    severity = []
    rates = []
    for row in range(height):
        lat = bbox["north"] - (row + 0.5) * cell_h
        for col in range(width):
            lon = bbox["west"] + (col + 0.5) * cell_w
            x, y = transformer.transform(lon, lat)
            grid_col = int((x - ORIGIN_X) // CELL_M)
            grid_row = int((ORIGIN_Y - y) // CELL_M)
            if 0 <= grid_row < rows and 0 <= grid_col < cols:
                severity.append(int(grid[grid_row, grid_col]))
                rates.append(float(rate[grid_row, grid_col]) if rate is not None else 0.0)
            else:
                severity.append(0)
                rates.append(0.0)
    return severity, rates


def to_vertical(rate_los: float) -> float:
    """تحويل تقريبي إلى رأسية بافتراض حركة رأسية بحتة. إرشادي فقط."""
    return rate_los / math.cos(math.radians(INCIDENCE_DEG))


def summarise(rate: np.ndarray, sigma: np.ndarray, coverage: np.ndarray,
              severity: np.ndarray) -> dict:
    valid = np.isfinite(rate) & np.isfinite(sigma) & (sigma > 0)
    cores = {
        "Kharif": {"lon": 44.09, "lat": 15.85},
        "Khamir": {"lon": 43.9536, "lat": 15.9879},
        "Bani Suraim": {"lon": 43.9602, "lat": 16.1253},
    }
    transformer = Transformer.from_crs("EPSG:4326", f"EPSG:{EPSG}", always_xy=True)
    core_stats = {}
    for name, point in cores.items():
        x, y = transformer.transform(point["lon"], point["lat"])
        col = int((x - ORIGIN_X) // CELL_M)
        row = int((ORIGIN_Y - y) // CELL_M)
        block = rate[max(0, row - 2):row + 3, max(0, col - 2):col + 3]
        block_sigma = sigma[max(0, row - 2):row + 3, max(0, col - 2):col + 3]
        block_severity = severity[max(0, row - 2):row + 3, max(0, col - 2):col + 3]
        mean_rate = float(np.nanmean(block))
        mean_sigma = float(np.nanmean(block_sigma))
        core_stats[name] = {
            "los_rate_mm_yr": round(mean_rate, 2),
            "sigma_mm_yr": round(mean_sigma, 2),
            "sigma_multiple": round(mean_rate / mean_sigma, 1) if mean_sigma else None,
            "vertical_indicative_mm_yr": round(to_vertical(mean_rate), 2),
            "flagged_cells": int((block_severity > 0).sum()),
            "max_severity": int(block_severity.max()),
        }
    return {
        "cores": core_stats,
        "cells_severe": int((severity == 2).sum()),
        "cells_warning": int((severity == 1).sum()),
        "cells_total": int(severity.size),
        "coverage_median": round(float(np.median(coverage)), 3),
        "valid_rate_cells": int(valid.sum()),
    }
