"""Where the fast pilots turned in past AAT areas, and their typical AAT speed (spec 006, AC10-
AC11).

For each fast flight on a past assigned area task, the turn in each area is the fix inside the
area (after the pilot's start and after the turn in the area before) that makes the longest
distance from the previous turn to the next area's centre, an approximation of how the scorer
picks it. Turns of different flights within ``within_m`` of a busy turn form a *turn spot*
(at least ``min_flights`` flights). Only counts and mean positions are kept, no flight ids.

The typical AAT speed is the median, over past AAT days (per class with at least five 15 m
finishers), of the median of that day's five best 15 m speeds. It is used only for distance
and time on the task sheet, never for a height.
"""

from __future__ import annotations

import math
import re
import statistics
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np
import numpy.typing as npt

from comp_prep.flights.igc import Track

AAT_TYPE = "Assigned Area Task"
TOP_SPEEDS = 5
SPOT_WITHIN_M = 3000.0  # spec 006 AC11: turns within 3 km of each other
SPOT_MIN_FLIGHTS = 2
EARTH_RADIUS_M = 6_371_000.0
FloatArray = npt.NDArray[np.float64]
TaskKey = tuple[str, str, int]  # contest, class, task number

_RADIUS = re.compile(r"R=\s*([\d.]+)\s*(km|m)\b", re.IGNORECASE)
_RADIAL = re.compile(r"Radial([12])=\s*([\d.]+)", re.IGNORECASE)


@dataclass(frozen=True)
class PastArea:
    lat_deg: float
    lon_deg: float
    radius_m: float
    sides: tuple[float, float] | None  # clockwise; None = cylinder


@dataclass(frozen=True)
class PastTask:
    start: tuple[float, float]
    areas: tuple[PastArea, ...]
    finish: tuple[float, float]


@dataclass(frozen=True)
class TurnSpot:
    name: str
    lat_deg: float
    lon_deg: float
    flights: int
    days: int


def parse_zone(text: str) -> tuple[float, tuple[float, float] | None] | None:
    """'Cylinder R=20.00 km' or 'R=20.00 km, Radial1=120.0°, Radial2=300.0°' -> (radius, sides);
    None for a shape that is not a cylinder or sector (e.g. a line)."""
    if text.lower().startswith("line"):
        return None
    found = _RADIUS.search(text)
    if found is None:
        return None
    try:
        radius = float(found.group(1)) * (1000.0 if found.group(2).lower() == "km" else 1.0)
    except ValueError:  # e.g. "R=1.2.3 km": the task is left out as unreadable
        return None
    if not 0 < radius <= 100_000:
        return None
    radials = dict(_RADIAL.findall(text))
    if "1" in radials and "2" in radials:
        # The sector runs clockwise from Radial2 to Radial1: the one past Rieti sector
        # ("Radial1=120, Radial2=300", the same area as SeeYou's A12=210) was turned in around
        # 30 deg by every pilot (spec 006, review of step 2a).
        return radius, (float(radials["2"]) % 360.0, float(radials["1"]) % 360.0)
    return radius, None


def read_aat_tasks(catalogue_db: Path) -> dict[TaskKey, PastTask]:
    """Past AAT tasks with readable areas (any other task is left out)."""
    with duckdb.connect(str(catalogue_db), read_only=True) as con:
        rows = con.execute(
            "SELECT DISTINCT p.contest_slug, p.class_slug, p.task_number, p.point_index, "
            "p.point_type, p.lat_deg, p.lon_deg, p.zone FROM task_points p "
            "WHERE (p.contest_slug, p.class_slug, p.task_number) IN (SELECT contest_slug, "
            "class_slug, task_number FROM task_days WHERE task_type = ?) "
            "ORDER BY 1, 2, 3, 4",
            [AAT_TYPE],
        ).fetchall()
    points: dict[TaskKey, list[tuple[str, float, float, str]]] = defaultdict(list)
    for contest, class_slug, number, _, kind, lat, lon, zone in rows:
        points[(str(contest), str(class_slug), int(number))].append(
            (str(kind), float(lat), float(lon), str(zone or ""))
        )
    tasks: dict[TaskKey, PastTask] = {}
    for key, pts in points.items():
        if len(pts) < 3 or pts[0][0] != "start":
            continue
        areas = []
        for _, lat, lon, zone in pts[1:-1]:
            shape = parse_zone(zone)
            if shape is None:
                break
            areas.append(PastArea(lat, lon, shape[0], shape[1]))
        else:
            tasks[key] = PastTask((pts[0][1], pts[0][2]), tuple(areas), (pts[-1][1], pts[-1][2]))
    return tasks


def typical_aat_speed_kmh(catalogue_db: Path) -> tuple[float | None, int]:
    """(median of the past AAT days' top-5 median 15 m speeds, days behind it)."""
    with duckdb.connect(str(catalogue_db), read_only=True) as con:
        rows = con.execute(
            "SELECT r.contest_slug, r.class_slug, r.task_number, r.speed_kmh FROM results r "
            "WHERE (r.contest_slug, r.class_slug, r.task_number) IN (SELECT contest_slug, "
            "class_slug, task_number FROM task_days WHERE task_type = ?) "
            "AND r.status = 'finished' AND r.wingspan_m = 15 AND r.speed_kmh > 0",
            [AAT_TYPE],
        ).fetchall()
    groups: dict[TaskKey, list[float]] = defaultdict(list)
    for contest, class_slug, number, speed in rows:
        if isinstance(speed, int | float) and math.isfinite(speed):
            groups[(str(contest), str(class_slug), int(number))].append(float(speed))
    days = [
        statistics.median(sorted(speeds, reverse=True)[:TOP_SPEEDS])
        for speeds in groups.values()
        if len(speeds) >= TOP_SPEEDS
    ]
    return (statistics.median(days) if days else None), len(days)


def _distances(lat0: float, lon0: float, lat: FloatArray, lon: FloatArray) -> FloatArray:
    p0, p = math.radians(lat0), np.radians(lat)
    dp, dl = p - p0, np.radians(lon - lon0)
    a = np.sin(dp / 2) ** 2 + math.cos(p0) * np.cos(p) * np.sin(dl / 2) ** 2
    return np.asarray(2 * EARTH_RADIUS_M * np.arcsin(np.minimum(1.0, np.sqrt(a))))


def _bearings(lat0: float, lon0: float, lat: FloatArray, lon: FloatArray) -> FloatArray:
    p0, p = math.radians(lat0), np.radians(lat)
    dl = np.radians(lon - lon0)
    x = np.sin(dl) * np.cos(p)
    y = math.cos(p0) * np.sin(p) - math.sin(p0) * np.cos(p) * np.cos(dl)
    return np.asarray(np.degrees(np.arctan2(x, y)) % 360.0)


def _inside(area: PastArea, lat: FloatArray, lon: FloatArray) -> npt.NDArray[np.bool_]:
    inside = _distances(area.lat_deg, area.lon_deg, lat, lon) <= area.radius_m
    if area.sides is not None:
        start, end = area.sides
        width = (end - start) % 360.0
        if width:
            off = (_bearings(area.lat_deg, area.lon_deg, lat, lon) - start) % 360.0
            inside &= off <= width
    return np.asarray(inside)


def flight_turns(track: Track, start_utc_s: float, task: PastTask) -> list[tuple[float, float]]:
    """The flight's turn in each area it reached, in order (stops at the first area missed)."""
    ok = np.isfinite(track.lat_deg) & np.isfinite(track.lon_deg) & (track.t_s >= start_utc_s)
    t, lat, lon = track.t_s[ok], track.lat_deg[ok], track.lon_deg[ok]
    turns: list[tuple[float, float]] = []
    previous = task.start
    after = start_utc_s
    for i, area in enumerate(task.areas):
        nxt = task.areas[i + 1] if i + 1 < len(task.areas) else None
        next_centre = (nxt.lat_deg, nxt.lon_deg) if nxt else task.finish
        here = _inside(area, lat, lon) & (t > after)
        idx = np.flatnonzero(here)
        if idx.size == 0:
            break
        if nxt is not None:  # the area counts until the pilot is in the next one (outside this)
            gone = np.flatnonzero(_inside(nxt, lat, lon) & ~_inside(area, lat, lon)
                                  & (np.arange(t.size) > idx[0]))  # fmt: skip
            if gone.size:
                idx = idx[idx < gone[0]]
        score = (_distances(*previous, lat[idx], lon[idx])
                 + _distances(*next_centre, lat[idx], lon[idx]))  # fmt: skip
        best = int(idx[int(np.argmax(score))])
        previous = (float(lat[best]), float(lon[best]))
        after = float(t[best])
        turns.append(previous)
    return turns


def turn_spots(
    turns: list[tuple[float, float, str, str]], within_m: float, min_flights: int
) -> list[TurnSpot]:
    """Busy turn places: the turn with most flights within ``within_m`` leads a spot made of
    those turns (its position is their mean), and so on. ``turns``: (lat, lon, flight, day)."""
    left = list(range(len(turns)))
    lat = np.array([x[0] for x in turns], dtype=np.float64)
    lon = np.array([x[1] for x in turns], dtype=np.float64)
    spots: list[TurnSpot] = []
    while left:
        idx = np.array(left)
        near = [idx[_distances(lat[i], lon[i], lat[idx], lon[idx]) <= within_m] for i in left]
        flights_near = [len({turns[i][2] for i in members}) for members in near]
        lead = max(range(len(left)), key=lambda j: (flights_near[j], len(near[j]), -left[j]))
        members = near[lead]
        flights = {turns[i][2] for i in members}
        if len(flights) < min_flights:
            break  # the place with most flights left has too few: so has every other
        spots.append(TurnSpot(
            f"S{len(spots) + 1}", float(np.mean(lat[members])), float(np.mean(lon[members])),
            len(flights), len({turns[i][3] for i in members}),
        ))  # fmt: skip
        taken = set(members.tolist())
        left = [i for i in left if i not in taken]
    return spots
