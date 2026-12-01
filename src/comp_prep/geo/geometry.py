"""Great-circle helpers on a spherical Earth (good to ~0.5 % over a few hundred km)."""

from __future__ import annotations

import math

EARTH_RADIUS_M = 6_371_000.0


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(a)))


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return math.degrees(math.atan2(x, y)) % 360.0


def destination(lat: float, lon: float, bearing: float, dist_m: float) -> tuple[float, float]:
    d = dist_m / EARTH_RADIUS_M
    p1, l1, b = math.radians(lat), math.radians(lon), math.radians(bearing)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(
        math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2)
    )
    return math.degrees(p2), (math.degrees(l2) + 540.0) % 360.0 - 180.0


def within_sides(bearing: float, start_radial: float, end_radial: float) -> bool:
    """True if ``bearing`` lies on the clockwise arc from ``start_radial`` to ``end_radial``."""
    width = (end_radial - start_radial) % 360.0
    return (bearing - start_radial) % 360.0 <= width if width else True


def inside_area(
    lat: float,
    lon: float,
    centre: tuple[float, float],
    outer_m: float,
    inner_m: float = 0.0,
    sides: tuple[float, float] | None = None,
) -> bool:
    """Inside a cylinder (``sides`` None) or a sector clockwise between ``sides``, with an
    optional hole of ``inner_m`` around the centre (an AAT area)."""
    d = distance_m(centre[0], centre[1], lat, lon)
    if not inner_m <= d <= outer_m:
        return False
    if sides is None or d == 0.0:
        return True
    return within_sides(bearing_deg(centre[0], centre[1], lat, lon), *sides)
