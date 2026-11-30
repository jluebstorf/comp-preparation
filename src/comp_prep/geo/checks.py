"""Plausibility checks on the organisers' turnpoints and landable fields (spec 003, AC4).

The checks never change the organisers' data; they only add findings. Findings whose kind is in
:data:`BLOCKING` keep a field out of every safety calculation, even if the PO has checked it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from comp_prep.geo.cup import Waypoint
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.terrain import Terrain

# Rieti airfield (LIQN), from the organisers' finish point.
RIETI_LAT = 42 + 25.782 / 60
RIETI_LON = 12 + 50.934 / 60
# Confirmed by the PO (spec 003): 250 km. The organisers' area reaches ~390 km, so real points in
# the far south are flagged (and blocked) until the PO decides on 500 km (spec 003, open question).
MAX_DISTANCE_FROM_RIETI_M = 250_000.0
DUPLICATE_DISTANCE_M = 200.0
ELEVATION_TOLERANCE_M = 50.0

IMPOSSIBLE = "impossible position"
DUPLICATE = "duplicate"
NO_TERRAIN = "no terrain height"
ELEVATION = "elevation mismatch"
WARNING_WORDS = "warning words"
MISSING = "missing data"
# Worst first; used for sorting the suspicious-field list.
SEVERITY = (IMPOSSIBLE, DUPLICATE, NO_TERRAIN, ELEVATION, WARNING_WORDS, MISSING)
BLOCKING = frozenset({IMPOSSIBLE, DUPLICATE, NO_TERRAIN})
_WORDS = ("VERY SHORT", "LAST RESORT", "GENERIC", "OBSTACLES", "NARROW", "SHORT")


@dataclass(frozen=True)
class Finding:
    kind: str
    reason: str


@dataclass(frozen=True)
class CheckedPoint:
    waypoint: Waypoint
    terrain_m: float | None
    findings: list[Finding]

    @property
    def kinds(self) -> list[str]:
        return [f.kind for f in self.findings]

    @property
    def worst(self) -> int:
        return min((SEVERITY.index(k) for k in self.kinds), default=len(SEVERITY))


def warning_words(description: str) -> list[str]:
    text = description.upper()
    found = []
    for word in _WORDS:
        pattern = re.compile(rf"\b{word}\b")
        if pattern.search(text):
            found.append(word)
            text = pattern.sub(" ", text)  # "VERY SHORT" is not also reported as "SHORT"
    return found


def check_points(waypoints: list[Waypoint], terrain: Terrain) -> list[CheckedPoint]:
    findings: dict[int, list[Finding]] = {i: [] for i in range(len(waypoints))}
    heights: dict[int, float | None] = {}
    for i, wp in enumerate(waypoints):
        far_m = distance_m(RIETI_LAT, RIETI_LON, wp.lat_deg, wp.lon_deg)
        if far_m > MAX_DISTANCE_FROM_RIETI_M:
            findings[i].append(
                Finding(
                    IMPOSSIBLE,
                    f"{far_m / 1000:.0f} km from Rieti "
                    f"(limit {MAX_DISTANCE_FROM_RIETI_M / 1000:.0f} km)",
                )
            )
            heights[i] = None
            continue
        heights[i] = terrain.height_m(wp.lat_deg, wp.lon_deg)
        if wp.landable and terrain.is_sea(wp.lat_deg, wp.lon_deg):
            findings[i].append(Finding(IMPOSSIBLE, "the terrain model shows open sea here"))
        terrain_m = heights[i]
        if terrain_m is None:
            if wp.landable:
                findings[i].append(Finding(NO_TERRAIN, "terrain height unknown at this position"))
        elif wp.elevation_m is not None:
            diff = wp.elevation_m - terrain_m
            if abs(diff) > ELEVATION_TOLERANCE_M:
                findings[i].append(
                    Finding(
                        ELEVATION,
                        f"stated {wp.elevation_m:.0f} m, terrain {terrain_m:.0f} m ({diff:+.0f} m)",
                    )
                )
        words = warning_words(wp.description)
        if words:
            findings[i].append(Finding(WARNING_WORDS, ", ".join(words)))
        if wp.landable:
            missing = []
            if wp.elevation_m is None:
                missing.append("elevation")
            if wp.runway_length_m is None:
                missing.append("runway length")
            if not wp.runway_dir_deg:
                missing.append("runway direction (empty or 0)")
            if missing:
                findings[i].append(Finding(MISSING, "no " + ", no ".join(missing)))
    _duplicates(waypoints, findings)
    return [CheckedPoint(wp, heights[i], findings[i]) for i, wp in enumerate(waypoints)]


def _duplicates(waypoints: list[Waypoint], findings: dict[int, list[Finding]]) -> None:
    for i, a in enumerate(waypoints):
        for j in range(i + 1, len(waypoints)):
            b = waypoints[j]
            if a.landable != b.landable:
                continue  # a turnpoint on top of an airfield is normal
            same_name = a.name.strip().lower() == b.name.strip().lower()
            gap_m = distance_m(a.lat_deg, a.lon_deg, b.lat_deg, b.lon_deg)
            if same_name or gap_m <= DUPLICATE_DISTANCE_M:
                how = "same name" if same_name else f"{gap_m:.0f} m apart"
                findings[i].append(Finding(DUPLICATE, f"also listed as '{b.name}' ({how})"))
                findings[j].append(Finding(DUPLICATE, f"also listed as '{a.name}' ({how})"))
