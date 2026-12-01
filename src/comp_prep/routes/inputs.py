"""The 15 m flights with their results, climbs, glides and engine signals (spec 005).

Reads the flight database of ``comp-prep flights`` and the results of ``comp-prep catalogue``.
A flight scored in two classes (e.g. "unificata" next to "corsa") is one flight: it finished if
it finished in any class, its start is the earliest start, and it is fast if it is in the
fastest third of the finishers of any of its classes that day (PO, 2026-11-30).
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import duckdb

from comp_prep.flights.daystats import LOCAL_UTC_OFFSET_H

WINGSPAN_M = 15.0


@dataclass(frozen=True)
class ClimbRow:
    start_utc_s: float
    end_utc_s: float
    lat_deg: float
    lon_deg: float
    gain_m: float
    climb_mps: float
    top_gps_m: float  # NaN if unknown
    start_local_h: float


@dataclass(frozen=True)
class EngineRow:
    start_utc_s: float
    end_utc_s: float
    alt_start_m: float
    alt_end_m: float


@dataclass
class FlightInput:
    flight_id: str
    file: str
    day: date
    qnh_hpa: float | None
    release_utc_s: float | None
    altitude_checked: bool = True  # reliable and altitude not uncertain (comp-prep flights)
    finished: bool = False
    fast: bool = False
    start_utc_s: float | None = None  # the pilot's start (task start), None if unknown
    climbs: list[ClimbRow] = field(default_factory=list)
    glides: list[tuple[float, float]] = field(default_factory=list)  # (start, end) UTC s
    engine: list[EngineRow] = field(default_factory=list)
    tasks: list[tuple[str, str, int]] = field(default_factory=list)  # contest, class, task


def local_text_to_utc_s(text: str | None) -> float | None:
    """'14:47:33' (local time of day) -> seconds after midnight UTC; None if unreadable."""
    if not text:
        return None
    parts = text.strip().split(":")
    try:
        numbers = [int(p) for p in parts]
    except ValueError:
        return None
    if len(numbers) not in (2, 3) or not 0 <= numbers[0] < 24 or not 0 <= numbers[1] < 60:
        return None
    seconds = numbers[0] * 3600 + numbers[1] * 60 + (numbers[2] if len(numbers) == 3 else 0)
    return float(seconds - LOCAL_UTC_OFFSET_H * 3600)


def fast_flights(finishers: list[tuple[date, str, str, float]], divisor: int) -> set[str]:
    """Flight ids in the fastest 1/divisor (rounded up) of each (day, class) by speed."""
    groups: dict[tuple[date, str], list[tuple[float, str]]] = defaultdict(list)
    for day, class_slug, flight_id, speed in finishers:
        groups[(day, class_slug)].append((speed, flight_id))
    fast: set[str] = set()
    for rows in groups.values():
        rows.sort(key=lambda r: (-r[0], r[1]))
        fast.update(fid for _, fid in rows[: math.ceil(len(rows) / divisor)])
    return fast


def _num(value: object) -> float | None:
    if isinstance(value, int | float) and math.isfinite(value):
        return float(value)
    return None


def read_flights(flights_db: Path, catalogue_db: Path, fast_divisor: int) -> list[FlightInput]:
    """All 15 m flights, ordered by id. Raises duckdb.Error if a database cannot be read."""
    with duckdb.connect(str(flights_db), read_only=True) as con:
        con.execute(f"ATTACH '{_quoted(catalogue_db)}' AS cat (READ_ONLY)")
        rows = con.execute(
            "SELECT flight_id, file, day, qnh_hpa, release_local_h, reliable, altitude_uncertain "
            "FROM flights "
            "WHERE wingspan_m = ? ORDER BY flight_id",
            [WINGSPAN_M],
        ).fetchall()
        flights = {
            str(r[0]): FlightInput(
                flight_id=str(r[0]),
                file=str(r[1]),
                day=r[2],
                qnh_hpa=_num(r[3]),
                release_utc_s=None
                if _num(r[4]) is None
                else (float(r[4]) - LOCAL_UTC_OFFSET_H) * 3600,
                altitude_checked=bool(r[5]) and not bool(r[6]),
            )
            for r in rows
        }
        results = con.execute(
            "SELECT r.flight_id, r.day, r.class_slug, r.status, r.speed_kmh, r.start_time, "
            "r.contest_slug, r.task_number "
            "FROM cat.results r JOIN flights f USING (flight_id) WHERE f.wingspan_m = ?",
            [WINGSPAN_M],
        ).fetchall()
        climbs = con.execute(
            "SELECT c.flight_id, c.start_utc_s, c.end_utc_s, c.lat_deg, c.lon_deg, c.gain_m, "
            "c.climb_mps, c.top_gps_m, c.start_local_h FROM climbs c JOIN flights f "
            "USING (flight_id) WHERE f.wingspan_m = ? ORDER BY c.flight_id, c.start_utc_s",
            [WINGSPAN_M],
        ).fetchall()
        glides = con.execute(
            "SELECT g.flight_id, g.start_utc_s, g.end_utc_s FROM glides g JOIN flights f "
            "USING (flight_id) WHERE f.wingspan_m = ? ORDER BY g.flight_id, g.start_utc_s",
            [WINGSPAN_M],
        ).fetchall()
        engine = con.execute(
            "SELECT e.flight_id, e.start_utc_s, e.end_utc_s, e.alt_start_m, e.alt_end_m "
            "FROM engine_signals e JOIN flights f USING (flight_id) WHERE f.wingspan_m = ? "
            "ORDER BY e.flight_id, e.start_utc_s",
            [WINGSPAN_M],
        ).fetchall()
    finishers = []
    for fid, day, class_slug, status, speed, start_time, contest, number in results:
        flight = flights.get(str(fid))
        if flight is None:
            continue
        if contest is not None and number is not None:
            flight.tasks.append((str(contest), str(class_slug), int(number)))
        if status == "finished":
            flight.finished = True
            if _num(speed) is not None and speed > 0:
                finishers.append((day, str(class_slug), str(fid), float(speed)))
        start = local_text_to_utc_s(start_time)
        if start is not None and (flight.start_utc_s is None or start < flight.start_utc_s):
            flight.start_utc_s = start
    for fid in fast_flights(finishers, fast_divisor):
        flights[fid].fast = True
    for r in climbs:
        top = _num(r[7])
        flights[str(r[0])].climbs.append(
            ClimbRow(
                float(r[1]),
                float(r[2]),
                float(r[3]),
                float(r[4]),
                float(r[5]),
                float(r[6]),
                math.nan if top is None else top,
                float(r[8]),
            )
        )
    for r in glides:
        flights[str(r[0])].glides.append((float(r[1]), float(r[2])))
    for r in engine:
        flights[str(r[0])].engine.append(
            EngineRow(float(r[1]), float(r[2]), float(r[3]), float(r[4]))
        )
    return list(flights.values())


def _quoted(path: Path) -> str:
    return str(path).replace("'", "''")
