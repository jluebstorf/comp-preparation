"""Commit height, point of no return and fields along a route (spec 005, AC5-AC6).

Safety-critical: oracle-tested. The spec 004 engine is reused unchanged: its assumptions
(``sections/assumptions.toml``: degraded polar, headwind, arrival height, terrain clearance, GPS
margin, no lift), its glide ratio and its fields (``landables_for_safety`` only, ADR-0008). The
only difference: the glide follows the route's typical path to its end and then goes straight to
the field, instead of one straight line. For a field F at the end of path P (start S):

    commit = max(field height + arrival height + L / ratio,
                 max over the way of (terrain + terrain clearance + x / ratio)) + GPS margin

with L the length of the way S -> along P -> F and x the distance from S along it; terrain is
checked every ``path_sample_m`` with the highest grid point around each sample; a way with
unknown terrain is never used. The commit height is the least over all usable fields (not
emergency-only, Kat C), at any distance from the path's end (PO, 2026-11-30: with few usable
fields, none lies within 3 km of a route's end), rounded **up** to 10 m; above
``highest_start_m`` there is none. Nothing here uses observed heights or unchecked airfields
(ADR-0012).

**Point of no return**: from the start the glider is assumed at the (unrounded) commit height,
losing height at the same glide ratio with no lift. Along the path, every ``point_spacing_m``,
the height needed to reach the start area's best usable field (the one needing the least height
from S) is compared with the height left; the point of no return is the last point before the
first one where it is no longer enough.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from comp_prep.cards.safe_height import best_reach, required_height, round_up_10
from comp_prep.cards.settings import Settings as SafetySettings
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import SafeLandable
from comp_prep.geo.terrain import Terrain
from comp_prep.routes.hops import Point
from comp_prep.routes.network import distance_to_path_m

NO_FIELDS = "no usable fields"
FIELD_TOO_HIGH = "no usable field can be reached from the end from below {m:.0f} m"
TERRAIN_UNKNOWN = "terrain unknown on the way to every reachable field"


@dataclass(frozen=True)
class RouteHeights:
    commit_m_msl: float | None  # rounded up to 10 m; None: no field at the end
    commit_field: SafeLandable | None
    field_from_end_m: float | None  # straight distance from the path's end to that field
    limited_by: str  # "arrival" or "terrain"
    no_field_reason: str  # why there is no commit height ("" if there is one)
    start_field: SafeLandable | None  # the start area's best usable field
    pnr_along_m: float | None  # distance from the start; None: not even at the start
    pnr_point: Point | None
    pnr_whole_way: bool  # the start field stays within reach along the whole path
    fields_along: list[SafeLandable]  # usable fields within near_m of the path (Kat C included)
    terrain_unknown: bool  # a field was skipped because terrain on its way is unknown


def densify(path: Sequence[Point], spacing_m: float) -> list[tuple[float, float, float]]:
    """(lat, lon, along_m) at most ``spacing_m`` apart along the path, both ends included."""
    out = [(path[0][0], path[0][1], 0.0)]
    along = 0.0
    for a, b in itertools.pairwise(path):
        d = distance_m(*a, *b)
        n = max(1, math.ceil(d / spacing_m - 1e-9))  # 10000.0000001 m is still 20 x 500 m
        for i in range(1, n + 1):
            f = i / n
            out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, along + d * f))
        along += d
    return out


def path_required_height(
    path: Sequence[Point],
    field: SafeLandable,
    *,
    ratio: float,
    terrain: Terrain,
    settings: SafetySettings,
) -> tuple[float, str] | None:
    """Height (m MSL) needed at the path's start to fly along it and on to ``field``; None if
    terrain anywhere on the way is unknown."""
    way = densify([*path, (field.lat_deg, field.lon_deg)], settings.path_sample_m)
    lats = np.array([w[0] for w in way])
    lons = np.array([w[1] for w in way])
    x = np.array([w[2] for w in way])
    ground = terrain.heights_m(lats, lons, highest_corner=True)
    if not np.all(np.isfinite(ground)):
        return None
    arrival = field.field_elevation_m + settings.arrival_above_field_m + float(x[-1]) / ratio
    clearance = float(np.max(ground + settings.terrain_clearance_m + x / ratio))
    if clearance > arrival:
        return clearance + settings.gps_margin_m, "terrain"
    return arrival + settings.gps_margin_m, "arrival"


def route_heights(
    path: Sequence[Point],
    fields: Sequence[SafeLandable],
    *,
    ratio: float,
    terrain: Terrain,
    settings: SafetySettings,
    near_m: float,
    with_return: bool = True,
) -> RouteHeights:
    """``with_return=False`` skips the point of no return and the start field (slow; spec 006
    labels a leg from its commit height alone and works the rest out only for the legs shown):
    then ``start_field``, ``pnr_along_m`` and ``pnr_point`` are None."""
    planned = [f for f in fields if not f.emergency_only]
    end = path[-1]
    length = sum(distance_m(*a, *b) for a, b in itertools.pairwise(path))
    # The arrival term alone is a lower bound of the commit height: try fields in that order and
    # stop as soon as no further field can beat the best one (as in cards.safe_height).
    bounds = sorted(
        (
            f.field_elevation_m + settings.arrival_above_field_m + settings.gps_margin_m
            + (length + distance_m(*end, f.lat_deg, f.lon_deg)) / ratio,
            i,
        )
        for i, f in enumerate(planned)
    )  # fmt: skip
    best: tuple[float, str, SafeLandable] | None = None
    unknown = False
    for lower_bound, i in bounds:
        if lower_bound > settings.highest_start_m:
            break
        if best is not None and lower_bound >= best[0]:
            break
        f = planned[i]
        found = path_required_height(path, f, ratio=ratio, terrain=terrain, settings=settings)
        if found is None:
            unknown = True
            continue
        if best is None or found[0] < best[0]:
            best = (found[0], found[1], f)
    along = [f for f in fields if distance_to_path_m((f.lat_deg, f.lon_deg), path) <= near_m]
    along.sort(key=lambda f: (distance_to_path_m((f.lat_deg, f.lon_deg), path), f.name))
    if best is None or best[0] > settings.highest_start_m:
        if not planned:
            reason = NO_FIELDS
        elif best is None and unknown:
            reason = TERRAIN_UNKNOWN
        else:
            reason = FIELD_TOO_HIGH.format(m=settings.highest_start_m)
        return RouteHeights(None, None, None, "", reason, None, None, None, False, along, unknown)
    height, limited_by, field = best
    if not with_return:
        return RouteHeights(
            commit_m_msl=round_up_10(height),
            commit_field=field,
            field_from_end_m=distance_m(*end, field.lat_deg, field.lon_deg),
            limited_by=limited_by,
            no_field_reason="",
            start_field=None,
            pnr_along_m=None,
            pnr_point=None,
            pnr_whole_way=False,
            fields_along=along,
            terrain_unknown=unknown,
        )
    start = best_reach(*path[0], planned, ratio=ratio, terrain=terrain, settings=settings)
    pnr_along, pnr_point, whole = _point_of_no_return(
        path, height, start.field if start else None, ratio=ratio, terrain=terrain,
        settings=settings,
    )  # fmt: skip
    return RouteHeights(
        commit_m_msl=round_up_10(height),
        commit_field=field,
        field_from_end_m=distance_m(*end, field.lat_deg, field.lon_deg),
        limited_by=limited_by,
        no_field_reason="",
        start_field=start.field if start else None,
        pnr_along_m=pnr_along,
        pnr_point=pnr_point,
        pnr_whole_way=whole,
        fields_along=along,
        terrain_unknown=unknown,
    )


def _point_of_no_return(
    path: Sequence[Point],
    commit_m: float,
    start_field: SafeLandable | None,
    *,
    ratio: float,
    terrain: Terrain,
    settings: SafetySettings,
) -> tuple[float | None, Point | None, bool]:
    if start_field is None:
        return None, None, False
    last: tuple[float, Point] | None = None
    for lat, lon, along in densify(path, settings.point_spacing_m):
        needed = required_height(lat, lon, start_field, ratio=ratio, terrain=terrain,
                                 settings=settings)  # fmt: skip
        # 1 mm tolerance: exactly enough height (equal up to float noise) is enough
        if needed is None or commit_m - along / ratio < needed[0] - 1e-3:
            return (None, None, False) if last is None else (last[0], last[1], False)
        last = (along, (lat, lon))
    if last is None:  # densify always returns the start; kept for the type checker
        return None, None, False
    return last[0], last[1], True
