"""اشتقاق عوامل من شبكة الارتفاع: الانحدار، الفرق الارتفاعي المحلي، وأولوية الموضع.

كل ما يُحسب هنا مشتق من الارتفاع وحده. لا جيولوجيا، ولا آبار، ولا هبوط.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .hgt import HgtGrid

EARTH_RADIUS_M = 6_371_008.8
ARCSEC_DEG = 1.0 / 3600.0


@dataclass(frozen=True)
class Window:
    """نافذة من شبكة الارتفاع تغطي حدود الحزمة، مع متوسط كل خلية إخراج."""

    west: float
    south: float
    east: float
    north: float
    width: int
    height: int

    @property
    def cell_size_deg(self) -> float:
        return (self.east - self.west) / self.width


def _meters_per_deg(lat: float) -> tuple[float, float]:
    lat_rad = math.radians(lat)
    y = math.pi * EARTH_RADIUS_M / 180.0
    x = y * math.cos(lat_rad)
    return x, y


def _window_slice(grid: HgtGrid, win: Window) -> tuple[int, int, int, int]:
    row0 = int(round((grid.north - win.north) / grid.deg_per_row))
    row1 = int(round((grid.north - win.south) / grid.deg_per_row))
    col0 = int(round((win.west - grid.west) / grid.deg_per_col))
    col1 = int(round((win.east - grid.west) / grid.deg_per_col))
    if row0 < 0 or col0 < 0 or row1 >= grid.rows or col1 >= grid.cols:
        raise ValueError(
            f"حدود الحزمة تخرج عن شبكة الارتفاع المحمّلة: الصفوف {row0}–{row1} من {grid.rows}، "
            f"والأعمدة {col0}–{col1} من {grid.cols}."
        )
    return row0, row1, col0, col1


def mean_elevation(grid: HgtGrid, win: Window) -> list[float]:
    """متوسط الارتفاع داخل كل خلية إخراج، بالأمتار."""
    row0, row1, col0, col1 = _window_slice(grid, win)
    rows = row1 - row0
    cols = col1 - col0
    out: list[float] = []
    for r in range(win.height):
        r0 = row0 + (r * rows) // win.height
        r1 = max(r0 + 1, row0 + ((r + 1) * rows) // win.height)
        for c in range(win.width):
            c0 = col0 + (c * cols) // win.width
            c1 = max(c0 + 1, col0 + ((c + 1) * cols) // win.width)
            total = 0
            count = 0
            for rr in range(r0, r1):
                base = rr * grid.cols
                for cc in range(c0, c1):
                    total += grid.values[base + cc]
                    count += 1
            out.append(total / count)
    return out


def slope_degrees(elev: list[float], win: Window) -> list[float]:
    """انحدار هورن على شبكة الإخراج، بالدرجات، من متوسطات الارتفاع."""
    step = win.cell_size_deg
    out: list[float] = []
    for r in range(win.height):
        lat = win.north - (r + 0.5) * step
        mx, my = _meters_per_deg(lat)
        dx = step * mx
        dy = step * my
        for c in range(win.width):
            e = elev[r * win.width + c]
            left = elev[r * win.width + max(c - 1, 0)]
            right = elev[r * win.width + min(c + 1, win.width - 1)]
            up = elev[max(r - 1, 0) * win.width + c]
            down = elev[min(r + 1, win.height - 1) * win.width + c]
            dzdx = (right - left) / (2 * dx)
            dzdy = (down - up) / (2 * dy)
            out.append(math.degrees(math.atan(math.hypot(dzdx, dzdy))))
    return out


def local_relief(elev: list[float], win: Window, radius_cells: int = 2) -> list[float]:
    """الفرق بين أعلى وأدنى ارتفاع داخل نافذة صغيرة حول كل خلية، بالأمتار."""
    out: list[float] = []
    for r in range(win.height):
        for c in range(win.width):
            lo = hi = elev[r * win.width + c]
            for rr in range(max(0, r - radius_cells), min(win.height, r + radius_cells + 1)):
                for cc in range(max(0, c - radius_cells), min(win.width, c + radius_cells + 1)):
                    value = elev[rr * win.width + cc]
                    lo = min(lo, value)
                    hi = max(hi, value)
            out.append(hi - lo)
    return out


def potential_from_terrain(
    slope: list[float], relief: list[float], flat_slope_deg: float = 12.0
) -> list[int]:
    """أولوية الموضع من التضاريس: أرض شبه مستوية داخل وادٍ ذي فرق ارتفاعي.

    القاعدة صريحة ومعلنة: 65% استواء السطح، 35% الفرق الارتفاعي المحلي.
    ليست درجة جدوى، ولا تعرف شيئًا عن الصخر أو الماء.
    """
    peak = max(relief) if relief else 1.0
    peak = peak or 1.0
    out: list[int] = []
    for s, rf in zip(slope, relief):
        flat = max(0.0, min(1.0, 1.0 - (s / flat_slope_deg)))
        valley = max(0.0, min(1.0, rf / peak))
        out.append(int(round(100 * (0.65 * flat + 0.35 * valley))))
    return out


def terrain_hazard(slope: list[float]) -> list[int]:
    """طبقة «لا تحفر» التضاريسية: 2 = انحدار شديد، 1 = تحذير، 0 = لا اعتراض."""
    out: list[int] = []
    for s in slope:
        if s >= 20.0:
            out.append(2)
        elif s >= 12.0:
            out.append(1)
        else:
            out.append(0)
    return out
