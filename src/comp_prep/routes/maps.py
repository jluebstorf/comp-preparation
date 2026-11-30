"""Traffic, thermal and danger maps from the per-flight results (spec 005, AC1-AC3)."""

from __future__ import annotations

import math
import statistics
from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import AirfieldPosition
from comp_prep.routes.flight import (
    AIRFIELD_LANDING,
    ENGINE_SAVE,
    LOW_SAVE,
    OUTLANDING,
    Event,
    LowPoint,
    nearest_airfield,
)
from comp_prep.routes.grid import Cell, Grid
from comp_prep.routes.inputs import ClimbRow
from comp_prep.routes.settings import Settings
from comp_prep.routes.terrain_floor import HeightModel, valley_floor_m


@dataclass(frozen=True)
class TrafficSquare:
    cell: Cell
    flights: int
    fast_flights: int


@dataclass(frozen=True)
class ThermalSquare:
    cell: Cell
    climbs: int
    flights: int
    median_climb_mps: float
    median_top_m_msl: float | None
    median_local_h: float
    weak: bool


@dataclass(frozen=True)
class Cluster:
    kind: str
    lat_deg: float
    lon_deg: float
    events: tuple[Event, ...]

    @property
    def days(self) -> int:
        return len({e.day for e in self.events})


def traffic_squares(
    per_flight: dict[str, set[Cell]], fast: set[str], min_flights: int
) -> list[TrafficSquare]:
    flights: dict[Cell, int] = defaultdict(int)
    fast_count: dict[Cell, int] = defaultdict(int)
    for fid, cells in per_flight.items():
        for cell in cells:
            flights[cell] += 1
            fast_count[cell] += fid in fast
    return [TrafficSquare(c, n, fast_count[c]) for c, n in sorted(flights.items())
            if n >= min_flights]  # fmt: skip


def thermal_squares(
    climbs: list[tuple[str, ClimbRow]], grid: Grid, weak_below: int
) -> list[ThermalSquare]:
    """``climbs`` = (flight id, climb). One square per cell where at least one climb started."""
    by_cell: dict[Cell, list[tuple[str, ClimbRow]]] = defaultdict(list)
    for fid, climb in climbs:
        by_cell[grid.cell(climb.lat_deg, climb.lon_deg)].append((fid, climb))
    squares = []
    for cell, rows in sorted(by_cell.items()):
        tops = [c.top_gps_m for _, c in rows if not math.isnan(c.top_gps_m)]
        n_flights = len({fid for fid, _ in rows})
        squares.append(
            ThermalSquare(
                cell=cell,
                climbs=len(rows),
                flights=n_flights,
                median_climb_mps=statistics.median(c.climb_mps for _, c in rows),
                median_top_m_msl=statistics.median(tops) if tops else None,
                median_local_h=statistics.median(c.start_local_h for _, c in rows),
                weak=n_flights < weak_below,
            )
        )
    return squares


# A GPS height this far below the valley floor is a faulty log, not a glider underground
# (GPS error and trees in the surface model are a few tens of metres).
BELOW_GROUND_FAULTY_M = 50.0


@dataclass(frozen=True)
class LowSaves:
    events: list[Event]
    terrain_unknown: int  # low points whose valley floor is unknown (not judged)
    faulty_gps: int = 0  # low points far below the ground: faulty GPS height (not judged)


def low_saves(
    points: list[LowPoint],
    terrain: HeightModel,
    airfields: list[AirfieldPosition],
    settings: Settings,
) -> LowSaves:
    if not points:
        return LowSaves([], 0)
    lats = np.array([p.lat_deg for p in points])
    lons = np.array([p.lon_deg for p in points])
    floor = valley_floor_m(terrain, lats, lons, settings.valley_floor_radius_m)
    events = []
    faulty = 0
    for point, ground in zip(points, floor, strict=True):
        if math.isnan(ground):
            continue
        above = point.gps_m_msl - float(ground)
        if above < -BELOW_GROUND_FAULTY_M:
            faulty += 1
            continue
        if above >= settings.low_save_below_m:
            continue
        distance, _ = nearest_airfield(point.lat_deg, point.lon_deg, airfields)
        if distance <= settings.low_save_away_m:
            continue
        events.append(
            Event(
                LOW_SAVE, point.day, point.lat_deg, point.lon_deg,
                f"{above:.0f} m above the valley floor, then +{point.climb_gain_m:.0f} m in "
                f"{point.climb_minutes:.0f} min",
                height_m=above,
            )
        )  # fmt: skip
    return LowSaves(events, int(np.isnan(floor).sum()), faulty)


def danger_group(kind: str) -> str:
    """Engine saves count as outlandings (PO, 2026-11-30): they cluster together."""
    return OUTLANDING if kind == ENGINE_SAVE else kind


def clusters(events: list[Event], within_m: float) -> tuple[list[Cluster], list[Event]]:
    """Events of the same group (``danger_group``) chained within ``within_m`` form a cluster
    (two or more events); the rest are single events. Clusters: most events first. A chain can
    be wider than ``within_m`` (single linkage); its position is the mean of its events."""
    parent = list(range(len(events)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(events):
        for j in range(i + 1, len(events)):
            b = events[j]
            if (
                danger_group(a.kind) == danger_group(b.kind)
                and distance_m(a.lat_deg, a.lon_deg, b.lat_deg, b.lon_deg) <= within_m
            ):
                parent[root(i)] = root(j)
    groups: dict[int, list[Event]] = defaultdict(list)
    for i, event in enumerate(events):
        groups[root(i)].append(event)
    found, single = [], []
    for members in groups.values():
        if len(members) == 1:
            single.append(members[0])
            continue
        members.sort(key=lambda e: (e.day, e.lat_deg, e.lon_deg))
        found.append(
            Cluster(
                kind=danger_group(members[0].kind),
                lat_deg=statistics.fmean(e.lat_deg for e in members),
                lon_deg=statistics.fmean(e.lon_deg for e in members),
                events=tuple(members),
            )
        )
    found.sort(key=lambda c: (-len(c.events), c.kind, c.lat_deg, c.lon_deg))
    single.sort(key=lambda e: (e.kind, e.day, e.lat_deg, e.lon_deg))
    return found, single


def split_by_start(
    climbs: list[tuple[str, ClimbRow, float | None]],
) -> tuple[list[tuple[str, ClimbRow]], list[tuple[str, ClimbRow]]]:
    """(on task, before the start). A climb counts as on task if it started at or after the
    pilot's start; with no known start it is put before the start (never claimed as on task)."""
    task, before = [], []
    for fid, climb, start in climbs:
        if start is not None and climb.start_utc_s >= start:
            task.append((fid, climb))
        else:
            before.append((fid, climb))
    return task, before


def home_airfields(takeoffs: list[str | None], min_share: float) -> set[str]:
    """Airfields at least ``min_share`` of the flights took off from (Rieti)."""
    known = [t for t in takeoffs if t is not None]
    return {name for name in set(known) if known.count(name) >= min_share * len(takeoffs)}


def drop_home_landings(events: list[Event], home: set[str]) -> list[Event]:
    return [e for e in events if not (e.kind == AIRFIELD_LANDING and e.place in home)]
