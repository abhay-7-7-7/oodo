"""Pure GPS boundary projection, self-intersection check, and Shoelace area calculation."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from app.algorithms.geo_math import haversine_km

ACRE_M2 = 4046.8564224
EARTH_RADIUS_M = 6371000.0
MAX_VERTICES = 300
MIN_POINTS = 4
MAX_SPAN_KM = 5.0


def _extract_lat_lng(pt: Any) -> tuple[float, float]:
    if isinstance(pt, Mapping):
        return float(pt["lat"]), float(pt["lng"])
    if isinstance(pt, Sequence) and not isinstance(pt, str | bytes) and len(pt) >= 2:
        return float(pt[0]), float(pt[1])
    raise ValueError("Boundary point must be {lat, lng} or (lat, lng)")


def _normalize_ring(points: Sequence[Any]) -> list[tuple[float, float]]:
    if len(points) < MIN_POINTS:
        raise ValueError(f"Polygon requires at least {MIN_POINTS} points (got {len(points)})")
    if len(points) > MAX_VERTICES:
        raise ValueError(f"Polygon exceeds maximum of {MAX_VERTICES} points")
    coords = [_extract_lat_lng(p) for p in points]
    for lat, lng in coords:
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0):
            raise ValueError(f"Invalid coordinates ({lat}, {lng})")
    if coords[0] == coords[-1]:
        ring = coords[:-1]
    else:
        ring = coords
    if len(ring) < 3 or len(set(ring)) < 3:
        raise ValueError("Polygon must contain at least 3 distinct vertices")
    return ring


def project_to_local_xy(points: Sequence[Any]) -> list[tuple[float, float]]:
    """Project WGS84 ``(lat, lng)`` points into local tangent-plane metres around centroid.

    Complexity: O(n) time and space.
    """
    ring = [_extract_lat_lng(p) for p in points]
    if not ring:
        return []
    mean_lat = sum(p[0] for p in ring) / len(ring)
    mean_lng = sum(p[1] for p in ring) / len(ring)
    cos_lat = math.cos(math.radians(mean_lat))
    out: list[tuple[float, float]] = []
    for lat, lng in ring:
        x = EARTH_RADIUS_M * math.radians(lng - mean_lng) * cos_lat
        y = EARTH_RADIUS_M * math.radians(lat - mean_lat)
        out.append((x, y))
    return out


def shoelace_area_m2(xy_points: Sequence[tuple[float, float]]) -> float:
    """Compute unsigned polygon area in m^2 using the Shoelace formula.

    Complexity: O(n) time, O(1) extra space.
    """
    n = len(xy_points)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x1, y1 = xy_points[i]
        x2, y2 = xy_points[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return abs(total) * 0.5


def _orient(a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: tuple[float, float], b: tuple[float, float], p: tuple[float, float]) -> bool:
    eps = 1e-9
    return (
        min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps
    )


def _segments_intersect(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> bool:
    o1 = _orient(a1, a2, b1)
    o2 = _orient(a1, a2, b2)
    o3 = _orient(b1, b2, a1)
    o4 = _orient(b1, b2, a2)
    eps = 1e-9

    if ((o1 > eps and o2 < -eps) or (o1 < -eps and o2 > eps)) and (
        (o3 > eps and o4 < -eps) or (o3 < -eps and o4 > eps)
    ):
        return True
    if abs(o1) <= eps and _on_segment(a1, a2, b1):
        return True
    if abs(o2) <= eps and _on_segment(a1, a2, b2):
        return True
    if abs(o3) <= eps and _on_segment(b1, b2, a1):
        return True
    if abs(o4) <= eps and _on_segment(b1, b2, a2):
        return True
    return False


def is_simple_polygon(xy_points: Sequence[tuple[float, float]]) -> bool:
    """Return True if the closed polygon boundary has no self-intersections.

    Complexity: O(n^2) time, O(1) extra space (bounded by ``n <= 300``).
    """
    n = len(xy_points)
    if n < 3 or n > MAX_VERTICES:
        return False

    for i in range(n):
        a1 = xy_points[i]
        a2 = xy_points[(i + 1) % n]
        if math.hypot(a2[0] - a1[0], a2[1] - a1[1]) <= 1e-6:
            return False
        for j in range(i + 1, n):
            # Adjacent edges share a vertex; check non-adjacent pairs only
            if j == (i + 1) % n or i == (j + 1) % n:
                continue
            b1 = xy_points[j]
            b2 = xy_points[(j + 1) % n]
            if _segments_intersect(a1, a2, b1, b2):
                return False
    return True


def polygon_area_acres(points: Sequence[Any]) -> float:
    """Validate GPS boundary polygon and return area in acres.

    Enforces: min 4 input points, closed or auto-closed, ``<= 300`` vertices,
    max span ``<= 5 km``, non-self-intersecting simple polygon, positive area.

    Complexity: O(n^2) time, O(n) space.
    """
    ring = _normalize_ring(points)

    # Check maximum span <= 5 km
    n = len(ring)
    for i in range(n):
        for j in range(i + 1, n):
            if haversine_km(ring[i][0], ring[i][1], ring[j][0], ring[j][1]) > MAX_SPAN_KM:
                raise ValueError(f"Polygon span exceeds {MAX_SPAN_KM} km")

    xy = project_to_local_xy(ring)
    if not is_simple_polygon(xy):
        raise ValueError("Polygon boundary must not self-intersect")

    area_m2 = shoelace_area_m2(xy)
    if area_m2 <= 0.0:
        raise ValueError("Polygon area must be positive")
    return area_m2 / ACRE_M2
