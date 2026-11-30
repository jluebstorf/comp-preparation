"""streckenflug.at field ratings and how they attach to landable fields (spec 003 AC9-AC11).

The catalogue ("Landewiesen", ADR-0010) writes the category and the year of the rating into each
name, e.g. ``"Alanno (Kat A 2021)"``: Kat A = green (preferred), Kat B = yellow (caution),
Kat C = red (emergency only). Its terms allow private use only, so the file stays under ``data/``.

An organisers' landable field takes the rating of the nearest catalogue field within
:data:`MATCH_M`. A catalogue field that no organisers' field takes becomes a landable field of its
own (source ``streckenflug.at``); an organisers' field 300 m to 1 km away is flagged as a possible
match. Nothing is guessed: a name without a category is reported with its line number.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

from comp_prep.geo.cup import Waypoint
from comp_prep.geo.geometry import distance_m

SOURCE = "streckenflug.at"
MATCH_M = 300.0
POSSIBLE_MATCH_M = 1000.0
OLD_BEFORE_YEAR = 2015
COLOUR = {"A": "green", "B": "yellow", "C": "red"}
_RATING = re.compile(r"^(?P<name>.*?)\s*\(\s*Kat\s+(?P<cat>[ABC])\s+(?P<year>(19|20)\d\d)\s*\)\s*$")


@dataclass(frozen=True)
class Rating:
    category: str  # "A", "B" or "C"
    year: int
    field: Waypoint  # the catalogue entry (name without the "(Kat ...)" part)

    @property
    def colour(self) -> str:
        return COLOUR[self.category]

    @property
    def emergency_only(self) -> bool:
        return self.category == "C"


@dataclass(frozen=True)
class Ratings:
    ratings: list[Rating]
    problems: list[tuple[int, str]]  # (line number in the catalogue, reason)


@dataclass(frozen=True)
class Matched:
    """Ratings attached to the landable fields, by index in the combined waypoint list."""

    waypoints: list[Waypoint]  # organisers' points, then catalogue-only fields
    rating: dict[int, Rating]
    possible_match: dict[int, tuple[str, float]]  # catalogue-only index -> (organisers' name, m)


def read_ratings(fields: list[Waypoint]) -> Ratings:
    ratings: list[Rating] = []
    problems: list[tuple[int, str]] = []
    for wp in fields:
        match = _RATING.match(wp.name)
        if match is None:
            problems.append((wp.line, f"'{wp.name}' has no category like '(Kat A 2021)'"))
            continue
        if not wp.landable:
            problems.append((wp.line, f"'{wp.name}' is not a landable type (style {wp.style})"))
            continue
        field = replace(wp, name=match.group("name").strip() or wp.name, source=SOURCE)
        ratings.append(Rating(match.group("cat"), int(match.group("year")), field))
    return Ratings(ratings, problems)


def attach(organisers: list[Waypoint], ratings: list[Rating]) -> Matched:
    """Give each organisers' landable field its nearest rating within 300 m; add the rest."""
    rating: dict[int, Rating] = {}
    taken: set[int] = set()
    for i, wp in enumerate(organisers):
        if not wp.landable:
            continue
        near = [
            (distance_m(wp.lat_deg, wp.lon_deg, r.field.lat_deg, r.field.lon_deg), k)
            for k, r in enumerate(ratings)
        ]
        close = [(d, k) for d, k in near if d <= MATCH_M]
        if close:
            _, k = min(close)
            rating[i] = ratings[k]
            taken.add(k)
    waypoints = list(organisers)
    possible: dict[int, tuple[str, float]] = {}
    landables = [wp for wp in organisers if wp.landable]
    for k, r in enumerate(ratings):
        if k in taken:
            continue
        index = len(waypoints)
        waypoints.append(r.field)
        rating[index] = r
        gaps = [
            (distance_m(r.field.lat_deg, r.field.lon_deg, wp.lat_deg, wp.lon_deg), wp.name)
            for wp in landables
        ]
        if gaps:
            gap_m, name = min(gaps)
            if gap_m <= POSSIBLE_MATCH_M:
                possible[index] = (name, gap_m)
    return Matched(waypoints, rating, possible)
