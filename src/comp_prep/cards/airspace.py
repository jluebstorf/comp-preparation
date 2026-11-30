"""Airspace limits near a card's height band (spec 004 AC4, ADR-0011 condition 3).

Limits given in pressure terms (flight level, or height above sea level, which the pilot sets with
QNH) are compared with the band in GPS height. They differ by about 150 m in summer, so a limit
within ``airspace_warning_m`` of the band is a warning; the tool never says "below the airspace".
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

FEET_M = 0.3048


@dataclass(frozen=True)
class Limit:
    zone: str
    which: str  # "floor" or "ceiling"
    raw: str  # as written in the file
    approx_m: float  # metres, as a pressure height


@dataclass(frozen=True)
class Zone:
    name: str
    outline: list[tuple[float, float]]
    limits: list[Limit]


def _metres(value: float | None, unit: str, reference: str) -> float | None:
    if value is None or reference in ("SFC", "AGL"):
        return None  # ground-relative limits are not compared with sea-level heights
    if unit == "FL":
        return value * 100 * FEET_M
    return value * FEET_M if unit == "ft" else value


def read_zones(geo_db: Path) -> list[Zone]:
    if not geo_db.exists():
        return []
    with duckdb.connect(str(geo_db), read_only=True) as con:
        rows = con.execute(
            """SELECT name, floor_raw, floor_value, floor_unit, floor_reference, ceiling_raw,
                      ceiling_value, ceiling_unit, ceiling_reference, outline_lat_deg,
                      outline_lon_deg FROM airspace_zones ORDER BY line"""
        ).fetchall()
    zones = []
    for r in rows:
        limits = []
        for which, raw, value, unit, ref in (("floor", *r[1:5]), ("ceiling", *r[5:9])):
            metres = _metres(value, unit or "", ref or "")
            if metres is not None:
                limits.append(Limit(str(r[0]), which, str(raw), metres))
        zones.append(Zone(str(r[0]), list(zip(r[9], r[10], strict=True)), limits))
    return zones


def inside(lat: float, lon: float, outline: list[tuple[float, float]]) -> bool:
    """Ray casting; ``outline`` is a list of (lat, lon)."""
    result = False
    j = len(outline) - 1
    for i, (lat_i, lon_i) in enumerate(outline):
        lat_j, lon_j = outline[j]
        if (lat_i > lat) != (lat_j > lat):
            cross = lon_i + (lat - lat_i) * (lon_j - lon_i) / (lat_j - lat_i)
            if lon < cross:
                result = not result
        j = i
    return result


def limits_near_band(
    points: list[tuple[float, float]],
    zones: list[Zone],
    band_low_m: float,
    band_high_m: float,
    margin_m: float,
) -> list[Limit]:
    """Limits of zones over the crossing that lie within ``margin_m`` of the band."""
    found = []
    for zone in zones:
        if len(zone.outline) < 3 or not any(inside(la, lo, zone.outline) for la, lo in points):
            continue
        for limit in zone.limits:
            if band_low_m - margin_m <= limit.approx_m <= band_high_m + margin_m:
                found.append(limit)
    return found
