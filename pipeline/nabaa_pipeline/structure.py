"""بنية الأرض: خطوط هيكلية مستخرجة من DEM، مدمجة مع فوالق GEM النشطة.

ما يخرج من هنا **فوالق محتملة وخطوط هيكلية**، لا فوالق مرسومة. كل عنصر يحمل
مصدره، والفارق مذكور في المانيفست وفي فجوة الطبقة.
"""

from __future__ import annotations

import json
import math
import os

import numpy as np

EARTH_RADIUS_M = 6_371_008.8


def dem_matrix(image, geom, scale_m: int):
    """مصفوفة ارتفاع (شمال→جنوب، غرب→شرق) من صورة Earth Engine."""
    band = image.bandNames().getInfo()[0]
    projected = image.unmask(-9999.0).reproject(crs="EPSG:4326", scale=scale_m)
    props = projected.sampleRectangle(region=geom).getInfo()["properties"]
    matrix = np.array(props[band], dtype=float)
    matrix[matrix == -9999.0] = np.nan
    return matrix


def extract_lineaments(matrix: np.ndarray, bbox: dict, min_length_m: float = 2000.0):
    """استخراج خطوط من حواف التضاريس: تنعيم، كشف حواف، ثم Hough احتمالي."""
    from scipy import ndimage
    from skimage.feature import canny
    from skimage.transform import probabilistic_hough_line

    filled = np.where(np.isnan(matrix), np.nanmedian(matrix), matrix)
    smooth = ndimage.gaussian_filter(filled, sigma=2.0)
    # تدرّج مقياسي: الحواف على DEM هي أعراض ridges ووديان، وهي ما نريد.
    edges = canny(smooth / max(1.0, np.nanstd(smooth)), sigma=2.0,
                  low_threshold=0.06, high_threshold=0.16)

    rows, cols = smooth.shape
    segments = probabilistic_hough_line(
        edges, threshold=8, line_length=20, line_gap=6, rng=7
    )

    lat_span = bbox["north"] - bbox["south"]
    lon_span = bbox["east"] - bbox["west"]
    lat_per_row = lat_span / rows
    lon_per_col = lon_span / cols

    def to_lonlat(point):
        col, row = point
        lon = bbox["west"] + (col + 0.5) * lon_per_col
        lat = bbox["north"] - (row + 0.5) * lat_per_row
        return lon, lat

    kept = []
    for (x1, y1), (x2, y2) in segments:
        lon1, lat1 = to_lonlat((x1, y1))
        lon2, lat2 = to_lonlat((x2, y2))
        length = haversine_m(lat1, lon1, lat2, lon2)
        if length < min_length_m:
            continue
        bearing = (math.degrees(math.atan2(lon2 - lon1, lat2 - lat1)) + 360) % 180
        kept.append(
            {
                "length_m": round(length),
                "bearing_deg": round(bearing),
                "coords": [[round(lon1, 6), round(lat1, 6)], [round(lon2, 6), round(lat2, 6)]],
            }
        )

    # إزالة التكرار: خطان بنفس الاتجاه وبنفس الموضع تقريبًا خط واحد.
    unique = []
    for candidate in sorted(kept, key=lambda item: -item["length_m"]):
        duplicate = False
        for existing in unique:
            if abs(candidate["bearing_deg"] - existing["bearing_deg"]) <= 6:
                midpoint_a = midpoint(candidate["coords"])
                midpoint_b = midpoint(existing["coords"])
                if haversine_m(midpoint_a[1], midpoint_a[0], midpoint_b[1], midpoint_b[0]) < 250:
                    duplicate = True
                    break
        if not duplicate:
            unique.append(candidate)
    return unique


def midpoint(coords):
    return [(coords[0][0] + coords[1][0]) / 2, (coords[0][1] + coords[1][1]) / 2]


def haversine_m(lat1, lon1, lat2, lon2):
    to_rad = math.radians
    dlat = to_rad(lat2 - lat1)
    dlon = to_rad(lon2 - lon1)
    h = (
        math.sin(dlat / 2) ** 2
        + math.cos(to_rad(lat1)) * math.cos(to_rad(lat2)) * math.sin(dlon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(h)))


def load_structure(path: str) -> list[dict]:
    """يقرأ ملف البنية ويحوّله إلى مقاطع بأسماء مصادرها."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    segments = []
    for feature in data.get("features", []):
        geometry = feature.get("geometry") or {}
        source = (feature.get("properties") or {}).get("source", "unknown")
        if geometry.get("type") != "LineString":
            continue
        coords = geometry["coordinates"]
        for index in range(len(coords) - 1):
            segments.append({"source": source, "a": coords[index], "b": coords[index + 1]})
    return segments


def distance_m_to_segments(lat: float, lon: float, segments: list[dict]) -> float:
    """أقرب مسافة أفقية من نقطة إلى أي مقطع، بالأمتار (تقريب مستوي محلي)."""
    if not segments:
        return float("inf")
    lat_m = 111_320.0
    lon_m = 111_320.0 * math.cos(math.radians(lat))
    best = float("inf")
    for segment in segments:
        ax = (segment["a"][0] - lon) * lon_m
        ay = (segment["a"][1] - lat) * lat_m
        bx = (segment["b"][0] - lon) * lon_m
        by = (segment["b"][1] - lat) * lat_m
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        t = 0.0 if length2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length2))
        px, py = ax + t * dx, ay + t * dy
        best = min(best, math.hypot(px, py))
    return best


def proximity_factor(distance_m: float) -> int:
    """قرب الخط البنيوي كعامل 0-100. القاعدة معلنة، وليست قياسًا هيدرولوجيًا."""
    if distance_m <= 300:
        return 100
    if distance_m <= 800:
        return 80
    if distance_m <= 1500:
        return 60
    if distance_m <= 3000:
        return 35
    return 15


def proximity_grid(segments: list[dict], bbox: dict, width: int, height: int) -> list[int]:
    """عامل القرب من أي خط بنيوي لكل خلية، محسوبًا متجهًا لا بحلقة على الخلايا."""
    if not segments:
        return [0] * (width * height)

    cell_w = (bbox["east"] - bbox["west"]) / width
    cell_h = (bbox["north"] - bbox["south"]) / height
    lons = np.array([bbox["west"] + (col + 0.5) * cell_w for col in range(width)])
    lats = np.array([bbox["north"] - (row + 0.5) * cell_h for row in range(height)])
    grid_lon, grid_lat = np.meshgrid(lons, lats)

    lat_m = 111_320.0
    lon_m = lat_m * np.cos(np.radians(grid_lat))

    best = np.full((height, width), np.inf)
    for segment in segments:
        ax = (segment["a"][0] - grid_lon) * lon_m
        ay = (segment["a"][1] - grid_lat) * lat_m
        bx = (segment["b"][0] - grid_lon) * lon_m
        by = (segment["b"][1] - grid_lat) * lat_m
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        with np.errstate(invalid="ignore", divide="ignore"):
            t = np.where(length2 > 0, -(ax * dx + ay * dy) / length2, 0.0)
        t = np.clip(t, 0.0, 1.0)
        px, py = ax + t * dx, ay + t * dy
        best = np.minimum(best, np.hypot(px, py))

    flat = best.ravel()
    factors = []
    for distance in flat:
        if not np.isfinite(distance):
            factors.append(0)
        elif distance <= 300:
            factors.append(100)
        elif distance <= 800:
            factors.append(80)
        elif distance <= 1500:
            factors.append(60)
        elif distance <= 3000:
            factors.append(35)
        else:
            factors.append(15)
    return factors
