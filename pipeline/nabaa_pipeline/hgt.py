"""قراءة شبكة ارتفاع SRTM بصيغة .hgt (ملف خام، 1 ثانية قوسية = 3601×3601).

نافذة حوض صنعاء تعبر خط 44° شرقًا، فتقع في ملفين. لذلك الشبكة هنا ليست مربعة
بالضرورة: لها عدد أعمدة وعدد صفوف مستقلان، وأصلها (غربها وشمالها) معلن. قراءة
ملف واحد ثم قصّ نافذة تمتد خارجه كانت ستعطي أعمدة من الملف الخطأ بلا أن تنبّه.
"""

from __future__ import annotations

import gzip
import struct
from dataclasses import dataclass

SIZE_1ARCSEC = 3601
SIZE_3ARCSEC = 1201


@dataclass(frozen=True)
class HgtGrid:
    """شبكة ارتفاع. الصف صفر هو الحد الشمالي، والعمود صفر هو الحد الغربي."""

    values: tuple[int, ...]
    cols: int
    rows: int
    west: float
    north: float
    deg_per_col: float
    deg_per_row: float
    tile: str

    @property
    def size(self) -> int:
        """عدد الأعمدة. بقي للتوافق مع الشيفرة التي تفترض شبكة مربعة."""
        return self.cols

    def at(self, row: int, col: int) -> int:
        row = min(max(row, 0), self.rows - 1)
        col = min(max(col, 0), self.cols - 1)
        return self.values[row * self.cols + col]

    def nearest(self, lat: float, lon: float) -> int:
        row = int(round((self.north - lat) / self.deg_per_row))
        col = int(round((lon - self.west) / self.deg_per_col))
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
    south = int(name[1:3])
    west = int(name[4:7])
    step = 1.0 / (size - 1)
    return HgtGrid(
        values=values,
        cols=size,
        rows=size,
        west=float(west),
        north=float(south + 1),
        deg_per_col=step,
        deg_per_row=step,
        tile=name,
    )


def mosaic(tiles: list[HgtGrid]) -> HgtGrid:
    """يلحم ملفات متجاورة شرقًا: العمود الحدّي مشترك فلا يُكرر."""
    if not tiles:
        raise ValueError("لا ملفات ارتفاع للحم.")
    ordered = sorted(tiles, key=lambda grid: grid.west)
    first = ordered[0]
    for index in range(1, len(ordered)):
        grid, previous = ordered[index], ordered[index - 1]
        if abs(grid.north - first.north) > 1e-9 or grid.rows != first.rows:
            raise ValueError("ملفات الارتفاع لا تتشارك خط العرض نفسه، فلا تُلحم صفوفها.")
        previous_east = previous.west + previous.deg_per_col * (previous.cols - 1)
        if abs(grid.west - previous_east) > 1e-6:
            raise ValueError(f"فجوة أو تداخل بين ملفي ارتفاع عند {previous_east}°.")

    cols = first.cols + sum(grid.cols - 1 for grid in ordered[1:])
    values: list[int] = []
    for row in range(first.rows):
        for index, grid in enumerate(ordered):
            start = 0 if index == 0 else 1
            base = row * grid.cols
            values.extend(grid.values[base + start: base + grid.cols])
    return HgtGrid(
        values=tuple(values),
        cols=cols,
        rows=first.rows,
        west=first.west,
        north=first.north,
        deg_per_col=first.deg_per_col,
        deg_per_row=first.deg_per_row,
        tile=first.tile,
    )
