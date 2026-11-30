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

from comp_prep.geo.cup import CupFile, Waypoint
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
    possible_match: dict[int, str]  # index -> reason (a near field from the other source)


def read_ratings(catalogue: CupFile) -> Ratings:
    """Ratings of the catalogue's fields; unreadable lines and names without a category are
    problems with their line numbers."""
    ratings: list[Rating] = []
    problems: list[tuple[int, str]] = list(catalogue.problems)
    for wp in catalogue.waypoints:
        match = _RATING.match(wp.name)
        if match is None:
            problems.append((wp.line, f"'{wp.name}' has no category like '(Kat A 2021)'"))
            continue
        if not wp.landable:
            problems.append((wp.line, f"'{wp.name}' is not a landable type (style {wp.style})"))
            continue
        field = replace(wp, name=match.group("name").strip() or wp.name, source=SOURCE)
        ratings.append(Rating(match.group("cat"), int(match.group("year")), field))
    return Ratings(ratings, sorted(problems))


def attach(organisers: list[Waypoint], ratings: list[Rating]) -> Matched:
    """Pair organisers' landable fields with catalogue fields within 300 m, one to one.

    Closest pairs first; a catalogue rating goes to one organisers' field only, so a field the
    club never rated cannot borrow a neighbour's rating. An organisers' field that lost its
    candidate gets a "possible match" note. Catalogue fields left over become fields of their own.
    """
    pairs = sorted(
        (distance_m(wp.lat_deg, wp.lon_deg, r.field.lat_deg, r.field.lon_deg), i, k)
        for i, wp in enumerate(organisers)
        if wp.landable
        for k, r in enumerate(ratings)
    )
    rating: dict[int, Rating] = {}
    taken: set[int] = set()
    possible: dict[int, str] = {}
    for gap_m, i, k in pairs:
        if gap_m > MATCH_M:
            break
        if i in rating or k in taken:
            continue
        rating[i] = ratings[k]
        taken.add(k)
    for gap_m, i, k in pairs:
        if gap_m > MATCH_M:
            break
        if i not in rating and i not in possible:
            possible[i] = (
                f"catalogue field '{ratings[k].field.name}' is {gap_m:.0f} m away but is "
                "matched with a nearer field; this one has no rating"
            )
    # A catalogue entry within 300 m of an organisers' field that it did not get describes the same
    # field: it is not added again (that would count the field twice or block it as a duplicate).
    near_but_not_taken: dict[int, tuple[int, float]] = {}
    for gap_m, i, k in pairs:
        if gap_m > MATCH_M:
            break
        if k not in taken and k not in near_but_not_taken:
            near_but_not_taken[k] = (i, gap_m)
    for k, (i, gap_m) in sorted(near_but_not_taken.items()):
        note = (
            f"catalogue field '{ratings[k].field.name}' ({gap_m:.0f} m away) is not used: "
            "another catalogue entry is nearer or was matched first"
        )
        possible[i] = f"{possible[i]}; {note}" if i in possible else note
    waypoints = list(organisers)
    landables = [wp for wp in organisers if wp.landable]
    for k, r in enumerate(ratings):
        if k in taken or k in near_but_not_taken:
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
                possible[index] = f"organisers' field '{name}' is {gap_m:.0f} m away"
    return Matched(waypoints, rating, possible)
