"""Plausibility checks on the organisers' turnpoints and landable fields (spec 003, AC4).

The checks never change the organisers' data; they only add findings. Findings whose kind is in
:data:`BLOCKING` keep a field out of every safety calculation, even if the PO has checked it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from comp_prep.geo.cup import ORGANISERS, Waypoint
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.ratings import OLD_BEFORE_YEAR, Matched, Rating
from comp_prep.geo.terrain import Terrain

# Rieti airfield (LIQN), from the organisers' finish point.
RIETI_LAT = 42 + 25.782 / 60
RIETI_LON = 12 + 50.934 / 60
# PO, 2026-11-30 (spec 003): 500 km. A typo catcher that also bounds the terrain download; the
# organisers' area reaches ~390 km from Rieti, "P AliTuscia" (945 km) is still caught.
MAX_DISTANCE_FROM_RIETI_M = 500_000.0
DUPLICATE_DISTANCE_M = 200.0
ELEVATION_TOLERANCE_M = 50.0

IMPOSSIBLE = "impossible position"
DUPLICATE = "duplicate"
DUPLICATE_RESOLVED = "duplicate (resolved)"
SAME_PLACE_ELEVATION_M = 20.0
NO_TERRAIN = "no terrain height"
ELEVATION = "elevation mismatch"
WARNING_WORDS = "warning words"
MISSING = "missing data"
# streckenflug.at ratings (ADR-0010). Not blocking: "rating not confirmed" only stops the rating
# from standing in for the PO's check (see comp_prep.geo.safety).
RATING_UNCONFIRMED = "rating not confirmed"
POSSIBLE_MATCH = "possible match"
OLD_RATING = "old rating"
# Worst first; used for sorting the suspicious-field list.
SEVERITY = (
    IMPOSSIBLE,
    DUPLICATE,
    NO_TERRAIN,
    RATING_UNCONFIRMED,
    ELEVATION,
    POSSIBLE_MATCH,
    OLD_RATING,
    WARNING_WORDS,
    DUPLICATE_RESOLVED,
    MISSING,
)
BLOCKING = frozenset({IMPOSSIBLE, DUPLICATE, NO_TERRAIN})
_WORDS = ("VERY SHORT", "LAST RESORT", "GENERIC", "OBSTACLES", "NARROW", "SHORT")


@dataclass(frozen=True)
class Finding:
    kind: str
    reason: str
    twin: int | None = None  # for duplicates: index of the other entry in the waypoint list


@dataclass(frozen=True)
class CheckedPoint:
    waypoint: Waypoint
    terrain_m: float | None
    findings: list[Finding]
    rating: Rating | None = None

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
            # Across sources the names differ in spelling ("GUBBIO" / "Gubbio" 450 m apart); the
            # rating match (300 m / 1 km) takes the place of the name check there.
            same_source = a.source == b.source
            same_name = same_source and a.name.strip().lower() == b.name.strip().lower()
            gap_m = distance_m(a.lat_deg, a.lon_deg, b.lat_deg, b.lon_deg)
            if same_name or gap_m <= DUPLICATE_DISTANCE_M:
                how = "same name" if same_name else f"{gap_m:.0f} m apart"
                findings[i].append(Finding(DUPLICATE, f"also listed as '{b.name}' ({how})", j))
                findings[j].append(Finding(DUPLICATE, f"also listed as '{a.name}' ({how})", i))


def _same_place(a: Waypoint, b: Waypoint) -> bool:
    if a.elevation_m is None or b.elevation_m is None:
        return False
    return (
        distance_m(a.lat_deg, a.lon_deg, b.lat_deg, b.lon_deg) <= DUPLICATE_DISTANCE_M
        and abs(a.elevation_m - b.elevation_m) <= SAME_PLACE_ELEVATION_M
    )


def resolve_duplicates(
    points: list[CheckedPoint], checked_yes: set[tuple[str, str]]
) -> list[CheckedPoint]:
    """A duplicate stops blocking the one entry the PO checked (PO, 2026-11-30, spec 003).

    Only when the PO checked exactly that entry and none of its twins, and every twin describes the
    same place (within 200 m and 20 m of elevation). The twins stay blocked. In every other case
    (both checked, entries disagree, same name and code twice) all entries stay blocked.
    """

    def key(i: int) -> tuple[str, str]:
        wp = points[i].waypoint
        return (wp.name, wp.code)

    def checked_by_po(i: int) -> bool:  # the checked list holds organisers' fields only
        return points[i].waypoint.source == ORGANISERS and key(i) in checked_yes

    def same_key(i: int, j: int) -> bool:  # ignoring case: "FIELD" and "Field" cannot be told apart
        return tuple(x.strip().lower() for x in key(i)) == tuple(x.strip().lower() for x in key(j))

    resolved = []
    for i, point in enumerate(points):
        twins = [f.twin for f in point.findings if f.kind == DUPLICATE and f.twin is not None]
        if not twins or not checked_by_po(i):
            resolved.append(point)
            continue
        twin_names = ", ".join(f"'{points[j].waypoint.name}'" for j in twins)
        if any(same_key(i, j) for j in twins):
            note = "same name and code twice: cannot tell the entries apart"
        elif any(checked_by_po(j) for j in twins):
            note = f"you checked both this entry and {twin_names}: set one back to no"
        elif not all(_same_place(point.waypoint, points[j].waypoint) for j in twins):
            note = f"{twin_names} gives a different position or elevation: check which is right"
        else:
            findings = [
                Finding(
                    DUPLICATE_RESOLVED,
                    f"checked by you; the twin '{points[f.twin].waypoint.name}' is not used",
                    f.twin,
                )
                if f.kind == DUPLICATE and f.twin is not None
                else f
                for f in point.findings
            ]
            resolved.append(replace(point, findings=findings))
            continue
        findings = [
            replace(f, reason=f"{f.reason}; {note}") if f.kind == DUPLICATE else f
            for f in point.findings
        ]
        resolved.append(replace(point, findings=findings))
    return resolved


def apply_ratings(points: list[CheckedPoint], matched: Matched) -> list[CheckedPoint]:
    """Attach streckenflug.at ratings and their findings (spec 003 AC10, ADR-0010).

    ``points`` are the checked points of ``matched.waypoints``, in the same order. A rating is
    confirmed only if its stated elevation agrees with the terrain at the field's position within
    50 m: two independent sources agreeing confirm the position.
    """
    result = []
    for i, point in enumerate(points):
        rating = matched.rating.get(i)
        findings = list(point.findings)
        if i in matched.possible_match:
            findings.append(Finding(POSSIBLE_MATCH, matched.possible_match[i]))
        if rating is None:
            result.append(replace(point, findings=findings))
            continue
        stated = rating.field.elevation_m
        if point.terrain_m is None or stated is None:
            findings.append(
                Finding(RATING_UNCONFIRMED, "no elevation in the catalogue or no terrain height")
            )
        elif abs(stated - point.terrain_m) > ELEVATION_TOLERANCE_M:
            findings.append(
                Finding(
                    RATING_UNCONFIRMED,
                    f"catalogue {stated:.0f} m, terrain {point.terrain_m:.0f} m "
                    f"({stated - point.terrain_m:+.0f} m): position not confirmed",
                )
            )
        if rating.year < OLD_BEFORE_YEAR:
            findings.append(
                Finding(OLD_RATING, f"rated in {rating.year}; the field may have changed")
            )
        result.append(replace(point, findings=findings, rating=rating))
    return result
