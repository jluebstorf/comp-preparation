"""Climb areas and the routes between them (spec 005, AC4; trap counts for AC5).

**Climb areas**: the 1 km thermal squares (climbs of at least the minimum gain after the start)
are taken busiest first; each becomes an area centre unless it lies within ``area_radius_m`` of
an earlier centre. Every climb belongs to the nearest centre within that radius. Areas with
climbs from fewer than ``area_min_flights`` flights are dropped. Numbered T1, T2, ... by flights.

**Routes**: hops (``hops.Hop``) whose first climb lies in area A and whose next climb lies in
another area B, grouped by (A, B): the order gives the direction. A group with hops from at
least ``route_min_flights`` different flights on at least ``route_min_days`` different days is a
route (one day's gaggle is not a pattern; PO, 2026-11-30). One hop per flight counts: the first.
The typical path is the median, point by point, of the hops' resampled paths. Numbered R1, R2,
... by flights.

**Reached share**: a flight whose last climb (any climb of the minimum gain after its start, not
only those of its glides: a pilot who climbed once and then landed out counts) before an
outlanding, engine save or landing at another airfield lies in A, and whose landing (or engine
start) is within ``area_radius_m`` of a route's path from A, did not reach the end of that route
(the nearest such route). A glide with an engine run inside it never counts as reaching the
end (the engine save counts as not reached), and a flight counts as failed on a route only if
it had not already reached its end before. Reached share = flights that reached B / (those +
those that did not).

**Trap count**: of the route's flights, those with an outlanding or engine save after arriving in
B and within ``trap_after_m`` of B's centre (spec 005, AC5).
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections import defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from comp_prep.geo.geometry import distance_m
from comp_prep.routes.flight import AIRFIELD_LANDING, ENGINE_SAVE, OUTLANDING, Event
from comp_prep.routes.grid import Grid
from comp_prep.routes.hops import Hop, Point
from comp_prep.routes.inputs import ClimbRow
from comp_prep.routes.maps import thermal_squares
from comp_prep.routes.settings import Settings


@dataclass(frozen=True)
class Area:
    number: int
    lat_deg: float
    lon_deg: float
    flights: int

    @property
    def name(self) -> str:
        return f"T{self.number}"


@dataclass(frozen=True)
class Route:
    number: int
    start: Area
    end: Area
    hops: tuple[Hop, ...]  # one per flight
    path: tuple[Point, ...]  # typical (median) path
    failed: int  # flights that set off from the start area this way and landed out before it
    failed_at_airfield: int  # ... and landed at another airfield before it
    landed_out_after: int  # of the route's flights: outlanding within trap_after_m after the end

    @property
    def name(self) -> str:
        return f"R{self.number}"

    @property
    def flights(self) -> int:
        return len(self.hops)

    @property
    def days(self) -> int:
        return len({h.day for h in self.hops})

    @property
    def fast_flights(self) -> int:
        return sum(h.fast for h in self.hops)

    @property
    def reached_share(self) -> float:
        return self.flights / (self.flights + self.failed + self.failed_at_airfield)

    @property
    def length_m(self) -> float:
        return path_length_m(self.path)


def path_length_m(path: Sequence[Point]) -> float:
    return sum(distance_m(*a, *b) for a, b in itertools.pairwise(path))


def distance_to_path_m(point: Point, path: Sequence[Point]) -> float:
    """Shortest distance from ``point`` to the polyline (flat projection around the point)."""
    scale_y = math.radians(1.0) * 6_371_000.0
    scale_x = scale_y * math.cos(math.radians(point[0]))

    def xy(p: Point) -> tuple[float, float]:
        return (p[1] - point[1]) * scale_x, (p[0] - point[0]) * scale_y

    best = math.inf
    for a, b in itertools.pairwise(path):
        (ax, ay), (bx, by) = xy(a), xy(b)
        dx, dy = bx - ax, by - ay
        length2 = dx * dx + dy * dy
        f = 0.0 if length2 == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / length2))
        best = min(best, math.hypot(ax + f * dx, ay + f * dy))
    if len(path) == 1:
        best = math.hypot(*xy(path[0]))
    return best


def climb_areas(climbs: list[tuple[str, ClimbRow]], grid: Grid, settings: Settings) -> list[Area]:
    squares = thermal_squares(climbs, grid, settings.weak_below_flights)
    squares.sort(key=lambda s: (-s.flights, -s.climbs, s.cell))
    centres: list[tuple[float, float]] = []
    for square in squares:
        lat, lon = grid.centre(square.cell)
        if all(distance_m(lat, lon, *c) > settings.area_radius_m for c in centres):
            centres.append((lat, lon))
    members: dict[int, set[str]] = defaultdict(set)
    for fid, climb in climbs:
        i = nearest_centre((climb.lat_deg, climb.lon_deg), centres, settings.area_radius_m)
        if i is not None:
            members[i].add(fid)
    kept = [(len(members[i]), centres[i]) for i in range(len(centres))
            if len(members[i]) >= settings.area_min_flights]  # fmt: skip
    kept.sort(key=lambda k: (-k[0], k[1]))
    return [Area(n, lat, lon, flights) for n, (flights, (lat, lon)) in enumerate(kept, 1)]


def nearest_centre(point: Point, centres: list[tuple[float, float]], radius_m: float) -> int | None:
    best: tuple[float, int | None] = (math.inf, None)
    for i, centre in enumerate(centres):
        d = distance_m(*point, *centre)
        if d <= radius_m and d < best[0]:
            best = (d, i)
    return best[1]


def median_path(paths: list[tuple[Point, ...]]) -> tuple[Point, ...]:
    n = len(paths[0])
    return tuple(
        (statistics.median(p[i][0] for p in paths), statistics.median(p[i][1] for p in paths))
        for i in range(n)
    )


def build_routes(
    areas: list[Area],
    hops: list[Hop],
    failures: list[Event],
    settings: Settings,
    climbs: dict[str, list[ClimbRow]],
) -> list[Route]:
    """``failures``: outlandings, engine saves and landings at other airfields (with flight id
    and time). ``climbs``: each flight's climbs of the minimum gain after its start."""
    centres = [(a.lat_deg, a.lon_deg) for a in areas]

    def area_of(climb: ClimbRow) -> Area | None:
        i = nearest_centre((climb.lat_deg, climb.lon_deg), centres, settings.area_radius_m)
        return None if i is None else areas[i]

    engine: dict[str, list[float]] = defaultdict(list)
    for e in failures:
        if e.kind == ENGINE_SAVE:
            engine[e.flight_id].append(e.utc_s)
    groups: dict[tuple[int, int], dict[str, Hop]] = defaultdict(dict)
    for hop in sorted(hops, key=lambda h: (h.flight_id, h.start_utc_s)):
        if any(hop.start_utc_s <= t <= hop.end_utc_s for t in engine[hop.flight_id]):
            continue  # an engine run on the way is no glide that reached the end

        start, end = area_of(hop.from_climb), area_of(hop.to_climb)
        if start is None or end is None or start == end:
            continue
        groups[(start.number, end.number)].setdefault(hop.flight_id, hop)
    by_number = {a.number: a for a in areas}
    candidates = []
    for (start_no, end_no), per_flight in groups.items():
        if len(per_flight) < settings.route_min_flights:
            continue
        if len({h.day for h in per_flight.values()}) < settings.route_min_days:
            continue
        chosen = tuple(sorted(per_flight.values(), key=lambda h: (h.day, h.flight_id)))
        path = median_path([h.path for h in chosen])
        candidates.append((by_number[start_no], by_number[end_no], chosen, path))
    failed = _failed_counts(candidates, climbs, failures, area_of, settings)
    candidates.sort(key=lambda c: (-len(c[2]), c[0].number, c[1].number))
    routes = []
    for n, (a, b, chosen, path) in enumerate(candidates, 1):
        routes.append(
            Route(
                n,
                a,
                b,
                chosen,
                path,
                failed.get((a.number, b.number, OUTLANDING), 0),
                failed.get((a.number, b.number, AIRFIELD_LANDING), 0),
                _landed_out_after(b, chosen, failures, settings),
            )
        )
    return routes


def _failed_counts(
    candidates: list[tuple[Area, Area, tuple[Hop, ...], tuple[Point, ...]]],
    climbs: dict[str, list[ClimbRow]],
    failures: list[Event],
    area_of: Callable[[ClimbRow], Area | None],
    settings: Settings,
) -> dict[tuple[int, int, str], int]:
    """Per (start, end) area numbers and OUTLANDING (field or engine) / AIRFIELD_LANDING: flights
    that left the start area on that route and did not reach the end."""
    counted: dict[tuple[int, int, str], set[str]] = defaultdict(set)
    for event in failures:
        before = [c for c in climbs.get(event.flight_id, []) if c.end_utc_s <= event.utc_s]
        if not before:
            continue  # no climb after its start: it never set off on a route from an area
        start = area_of(max(before, key=lambda c: c.end_utc_s))
        if start is None:
            continue
        options = [(distance_to_path_m((event.lat_deg, event.lon_deg), path), a, b, chosen)
                   for a, b, chosen, path in candidates if a == start]  # fmt: skip
        options = [o for o in options if o[0] <= settings.area_radius_m]
        if not options:
            continue
        _, a, b, chosen = min(options, key=lambda o: (o[0], o[2].number))
        if any(h.flight_id == event.flight_id and h.end_utc_s <= event.utc_s for h in chosen):
            continue  # it had already reached the end of this route (e.g. on its way out)
        group = AIRFIELD_LANDING if event.kind == AIRFIELD_LANDING else OUTLANDING
        counted[(a.number, b.number, group)].add(event.flight_id)
    return {k: len(v) for k, v in counted.items()}


def _landed_out_after(
    end: Area, hops: tuple[Hop, ...], failures: list[Event], settings: Settings
) -> int:
    arrived = {h.flight_id: h.end_utc_s for h in hops}
    landed = {
        e.flight_id
        for e in failures
        if e.kind in (OUTLANDING, ENGINE_SAVE)
        and e.flight_id in arrived
        and e.utc_s > arrived[e.flight_id]
        and distance_m(e.lat_deg, e.lon_deg, end.lat_deg, end.lon_deg) <= settings.trap_after_m
    }
    return len(landed)


def is_failure(event: Event) -> bool:
    """Events that end (or would have ended) a flight short of where it was going."""
    return event.kind in (OUTLANDING, ENGINE_SAVE, AIRFIELD_LANDING)
