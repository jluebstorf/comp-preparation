"""Minimum safe height along a crossing (spec 004, AC2). Safety-critical: oracle-tested.

For a point P and a usable field F (from ``landables_for_safety`` only), the height needed at P is

    max(field height + arrival height + d / glide ratio,
        max over the path of (terrain + terrain clearance + x / glide ratio)) + GPS margin

where d is the distance P→F, x the distance from P along the straight path, and the glide ratio
is the degraded polar's best glide over the ground in the assumed headwind. Terrain is checked
every ``path_sample_m`` (finer than the 30 m grid) using the highest of the four grid points
around each sample, so no peak is missed; a path with unknown terrain is never used. The card's
minimum safe height is the highest required height along the crossing, rounded **up** to 10 m.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from comp_prep.cards.sections import Section
from comp_prep.cards.settings import Settings
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import SafeLandable
from comp_prep.geo.terrain import Terrain


@dataclass(frozen=True)
class Reach:
    """The best field from one point and the height needed there."""

    field: SafeLandable
    height_m_msl: float
    limited_by: str  # "arrival" or "terrain" (which term of the formula decided)


@dataclass(frozen=True)
class PointResult:
    lat_deg: float
    lon_deg: float
    along_m: float
    best: Reach | None  # without emergency-only (Kat C) fields; None = no safe glide
    best_with_emergency: Reach | None
    terrain_unknown: bool = False  # a field was skipped because terrain on its path is unknown


@dataclass(frozen=True)
class SectionResult:
    section: Section
    points: list[PointResult]
    glide_ratio: float
    headwind_kmh: float

    @property
    def terrain_unknown(self) -> bool:
        return any(p.terrain_unknown for p in self.points)

    @property
    def no_safe_glide(self) -> list[PointResult]:
        return [p for p in self.points if p.best is None]

    @property
    def critical(self) -> PointResult | None:
        """The point needing the most height (None if any point has no safe glide)."""
        if self.no_safe_glide or not self.points:
            return None
        return max(self.points, key=lambda p: p.best.height_m_msl if p.best else 0.0)

    @property
    def min_safe_m_msl(self) -> float | None:
        critical = self.critical
        if critical is None or critical.best is None:
            return None
        return round_up_10(critical.best.height_m_msl)

    @property
    def min_safe_with_emergency_m_msl(self) -> float | None:
        heights = [p.best_with_emergency for p in self.points]
        if not heights or any(h is None for h in heights):
            return None
        return round_up_10(max(h.height_m_msl for h in heights if h is not None))

    @property
    def fields_relied_on(self) -> list[SafeLandable]:
        seen: dict[tuple[str, str, str], SafeLandable] = {}
        for p in self.points:
            if p.best:
                f = p.best.field
                seen.setdefault((f.source, f.name, f.code), f)
        return list(seen.values())


def round_up_10(height_m: float) -> float:
    """Never round a safety height down (python-src rule)."""
    return float(math.ceil(height_m / 10.0 - 1e-9) * 10)


def points_along(section: Section, spacing_m: float) -> list[tuple[float, float, float]]:
    """(lat, lon, along_m) every ``spacing_m`` from start to end, both ends included."""
    length = section.length_m
    n = max(1, math.ceil(length / spacing_m))
    return [
        (
            section.start_lat + (section.end_lat - section.start_lat) * i / n,
            section.start_lon + (section.end_lon - section.start_lon) * i / n,
            length * i / n,
        )
        for i in range(n + 1)
    ]


def required_height(
    lat: float,
    lon: float,
    field: SafeLandable,
    *,
    ratio: float,
    terrain: Terrain,
    settings: Settings,
) -> tuple[float, str] | None:
    """Height (m MSL) needed at (lat, lon) to reach ``field``; None if terrain is unknown."""
    d = distance_m(lat, lon, field.lat_deg, field.lon_deg)
    arrival = field.field_elevation_m + settings.arrival_above_field_m + d / ratio
    n = max(1, math.ceil(d / settings.path_sample_m))
    f = np.linspace(0.0, 1.0, n + 1)
    lats = lat + (field.lat_deg - lat) * f
    lons = lon + (field.lon_deg - lon) * f
    ground = terrain.heights_m(lats, lons, highest_corner=True)
    if not np.all(np.isfinite(ground)):
        return None
    clearance = float(np.max(ground + settings.terrain_clearance_m + f * d / ratio))
    if clearance > arrival:
        return clearance + settings.gps_margin_m, "terrain"
    return arrival + settings.gps_margin_m, "arrival"


def best_reach(
    lat: float,
    lon: float,
    fields: Sequence[SafeLandable],
    *,
    ratio: float,
    terrain: Terrain,
    settings: Settings,
) -> Reach | None:
    """The field needing the least height from (lat, lon); None if none is within reach."""
    return _search(lat, lon, fields, ratio=ratio, terrain=terrain, settings=settings)[0]


def _search(
    lat: float,
    lon: float,
    fields: Sequence[SafeLandable],
    *,
    ratio: float,
    terrain: Terrain,
    settings: Settings,
) -> tuple[Reach | None, bool]:
    """(best reach, whether a field was skipped because terrain on its path is unknown)."""
    bounds = sorted(
        (
            f.field_elevation_m
            + settings.arrival_above_field_m
            + settings.gps_margin_m
            + distance_m(lat, lon, f.lat_deg, f.lon_deg) / ratio,
            i,
        )
        for i, f in enumerate(fields)
    )
    best: Reach | None = None
    unknown = False
    for lower_bound, i in bounds:  # the arrival term alone is a lower bound: stop early
        if lower_bound > settings.highest_start_m:
            break
        if best is not None and lower_bound >= best.height_m_msl:
            break
        found = required_height(
            lat, lon, fields[i], ratio=ratio, terrain=terrain, settings=settings
        )
        if found is None:
            unknown = True
            continue
        height, limited_by = found
        if height <= settings.highest_start_m and (best is None or height < best.height_m_msl):
            best = Reach(fields[i], height, limited_by)
    return best, unknown


def section_result(
    section: Section,
    fields: Sequence[SafeLandable],
    *,
    ratio: float,
    headwind_kmh: float,
    terrain: Terrain,
    settings: Settings,
) -> SectionResult:
    planned = [f for f in fields if not f.emergency_only]
    points = []
    for lat, lon, along in points_along(section, settings.point_spacing_m):
        best, unknown = _search(lat, lon, planned, ratio=ratio, terrain=terrain, settings=settings)
        if len(planned) == len(fields):
            best_all, unknown_all = best, unknown  # no emergency-only field: same answer
        else:
            best_all, unknown_all = _search(
                lat, lon, fields, ratio=ratio, terrain=terrain, settings=settings
            )
        points.append(PointResult(lat, lon, along, best, best_all, unknown or unknown_all))
    return SectionResult(section, points, ratio, headwind_kmh)
