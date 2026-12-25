"""قراءة شبكة ارتفاع SRTM بصيغة .hgt (ملف خام، 1 ثانية قوسية = 3601×3601)."""

from __future__ import annotations

import gzip
import struct
from dataclasses import dataclass

SIZE_1ARCSEC = 3601
SIZE_3ARCSEC = 1201


@dataclass(frozen=True)
class HgtGrid:
    """شبكة ارتفاع. الصف صفر هو الحد الشمالي، والعمود صفر هو الحد الغربي."""

    size: int
    values: tuple[int, ...]
    tile: str

    def at(self, row: int, col: int) -> int:
        row = min(max(row, 0), self.size - 1)
        col = min(max(col, 0), self.size - 1)
        return self.values[row * self.size + col]

    def nearest(self, lat: float, lon: float) -> int:
        south = int(self.tile[1:3])
        west = int(self.tile[4:7])
        row = int(round((south + 1 - lat) * (self.size - 1)))
        col = int(round((lon - west) * (self.size - 1)))
        return self.at(row, col)


def read_hgt(path: str, tile: str | None = None) -> HgtGrid:
    """يقرأ .hgt أو .hgt.gz ويتحقق من أن الحجم مطابق للشبكة المتوقعة."""
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rb") as handle:  # type: ignore[operator]
        raw = handle.read()

    if len(raw) == SIZE_1ARCSEC * SIZE_1ARCSEC * 2:
        size = SIZE_1ARCSEC
    elif len(raw) == SIZE_3ARCSEC * SIZE_3ARCSEC * 2:
        size = SIZE_3ARCSEC
    else:
        raise ValueError(
            f"حجم ملف الارتفاع غير متوقع: {len(raw)} بايت. "
            "المتوقع 3601×3601 أو 1201×1201 قيمة int16."
        )

    values = struct.unpack(f">{size * size}h", raw)
    name = tile or "N00E000"
    return HgtGrid(size=size, values=values, tile=name)
