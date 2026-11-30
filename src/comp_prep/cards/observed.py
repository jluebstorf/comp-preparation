"""Observed heights of the 15 m pilots through each key crossing (spec 004, AC3).

All heights are GPS height in m above sea level (geoid), never pressure height (ADR-0011). They
describe what other pilots did; they never lower a minimum safe height.

Crossing rule (start -> end only), on a flat projection around the section start:
- ``along`` = distance along the line start -> end, ``cross`` = distance to the side of it; a fix
  is *inside* the corridor if ``|cross| <= corridor_km / 2``.
- **Entry**: a fix inside with ``along < 0`` followed by a fix inside with
  ``0 <= along <= 10 %`` of the length (the start line crossed forwards). Entry time and height
  are interpolated at ``along = 0``.
- **Exit**: the first later fix inside with ``along >= length``; exit time interpolated at
  ``along = length``.
- Between entry and exit the flight must not go back behind the start inside the corridor (it
  then sets off again: the later entry counts, e.g. after circling over the start point) and
  must not be outside the corridor, or without fixes, for more than ``MAX_OUTSIDE_S``.
- Flying end -> start never counts; a flight crossing twice counts its first crossing.
- ``speed_kmh`` = section length / (exit time - entry time).
- ``last_climb_top_m_msl`` = GPS top of the last climb that *started* before entry. A climb still
  going on at entry (circling while drifting over the start line) is the one the pilot left to
  cross, so it counts.

``excluded`` counts flights that crossed the section but were left out, by reason. Logs that are
missing or cannot be read are counted for every section, because their path is unknown.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import duckdb
import numpy as np

from comp_prep.cards.sections import Section
from comp_prep.flights.altitude import DATUM_UNKNOWN_NOTE, altitude_msl
from comp_prep.flights.igc import FloatArray, IgcError, Track, read_track
from comp_prep.flights.phases import flight_window

WINGSPAN_M = 15.0
ENTRY_WINDOW_SHARE = 0.10
MAX_OUTSIDE_S = 60.0
WEAK_BELOW_FLIGHTS = 5

NO_FLIGHT_DATA = "no flight data (run comp-prep flights on the Mac)"
UNREADABLE_FLIGHT_DATA = "flight data cannot be read (run comp-prep flights again)"
NOT_RELIABLE = "not reliable"
ALTITUDE_UNCERTAIN = "altitude uncertain"
DATUM_UNKNOWN = "unknown GPS datum"
NO_GPS_AT_ENTRY = "no GPS height at entry"
LOG_MISSING = "log file missing"
UNREADABLE_LOG = "unreadable log"
COULD_NOT_ANALYSE = "could not be analysed"


@dataclass(frozen=True)
class Crossing:
    """One flight through one section."""

    flight_id: str
    day: date
    entry_m_msl: float  # GPS height at entry into the corridor at the start end
    last_climb_top_m_msl: float | None  # GPS top of the last climb started before entry
    speed_kmh: float  # section length / (exit time - entry time)
    entry_utc_s: float = math.nan
    exit_utc_s: float = math.nan


@dataclass(frozen=True)
class Observed:
    """Per section. ``weak`` with fewer than WEAK_BELOW_FLIGHTS flights; no data if zero."""

    crossings: list[Crossing]
    n_flights: int
    n_days: int
    fast_entry_m_msl: float | None  # median entry height of the fastest third (by speed)
    band_top_m_msl: float | None  # median last-climb top of the fastest third
    weak: bool
    excluded: dict[str, int]
    # Diagnosis (why a crossing may show no flights): 15 m logs read, flights that came into the
    # corridor between start and end at all, and flights that crossed it end -> start instead.
    flights_read: int = 0
    near_flights: int = 0
    reverse_crossings: int = 0


@dataclass(frozen=True)
class _FlightRow:
    flight_id: str
    file: str
    day: date
    reliable: bool
    altitude_uncertain: bool
    qnh_hpa: float | None


@dataclass(frozen=True)
class _Pass:
    """Where a track crosses a section (geometry only)."""

    entry_utc_s: float
    exit_utc_s: float
    entry_m_msl: float


def observed_crossings(
    sections: list[Section], flights_db: Path, inbox: Path
) -> dict[str, Observed]:
    """Key = section name. Without a flights database every section gets zero flights and the
    marker NO_FLIGHT_DATA in ``excluded``; the run never stops for missing flight data."""
    if not flights_db.exists():
        return {s.name: _summarise([], {NO_FLIGHT_DATA: 0}) for s in sections}
    try:
        rows, climbs = _read_db(flights_db)
    except duckdb.Error:
        return {s.name: _summarise([], {UNREADABLE_FLIGHT_DATA: 0}) for s in sections}
    found: dict[str, list[Crossing]] = {s.name: [] for s in sections}
    excluded: dict[str, dict[str, int]] = {s.name: {} for s in sections}
    diagnosis: dict[str, list[int]] = {s.name: [0, 0, 0] for s in sections}
    for row in rows:
        problem, track = _open_log(inbox, row.file)
        if track is None:
            for counts in excluded.values():
                _count(counts, problem)
            continue
        try:
            for name, near, reverse in _diagnose(track, sections):
                diagnosis[name][0] += 1
                diagnosis[name][1] += near
                diagnosis[name][2] += reverse
            outcomes = _flight_outcomes(row, track, sections, climbs.get(row.flight_id, []))
        except (ValueError, ArithmeticError, IndexError) as error:
            # Boundary, as in flights.processing: one odd log must not stop the cards. The error
            # type is kept so a bug in this code shows as "could not be analysed", not as a
            # pilot's bad log; `comp-prep cards` reports the count and exits with 1.
            reason = f"{COULD_NOT_ANALYSE} ({type(error).__name__})"
            outcomes = [(s.name, reason) for s in sections]
        for name, outcome in outcomes:
            if isinstance(outcome, Crossing):
                found[name].append(outcome)
            else:
                _count(excluded[name], outcome)
    return {
        s.name: replace(
            _summarise(found[s.name], excluded[s.name]),
            flights_read=diagnosis[s.name][0],
            near_flights=diagnosis[s.name][1],
            reverse_crossings=diagnosis[s.name][2],
        )
        for s in sections
    }


def _diagnose(track: Track, sections: list[Section]) -> list[tuple[str, int, int]]:
    """Per section: (name, came into the corridor between start and end, crossed end -> start)."""
    no_heights = np.full(track.t_s.shape, math.nan)
    result = []
    for section in sections:
        along, cross, length = _project(section, track)
        inside = (np.abs(cross) <= section.corridor_km * 500.0) & (along >= 0) & (along <= length)
        backwards = replace(
            section,
            start_lat=section.end_lat,
            start_lon=section.end_lon,
            end_lat=section.start_lat,
            end_lon=section.start_lon,
        )
        reverse = find_pass(backwards, track, no_heights) is not None
        result.append((section.name, int(bool(inside.any())), int(reverse)))
    return result


def _flight_outcomes(
    row: _FlightRow, track: Track, sections: list[Section], climbs: list[tuple[float, float]]
) -> list[tuple[str, Crossing | str]]:
    """Per crossed section: the crossing, or the reason it is left out."""
    window = flight_window(track)
    altitude = altitude_msl(track, row.qnh_hpa, window[0] if window else None)
    reason = _exclusion(row, DATUM_UNKNOWN_NOTE in altitude.notes)
    outcomes: list[tuple[str, Crossing | str]] = []
    for section in sections:
        crossing = find_pass(section, track, altitude.alt_gps_m_msl)
        if crossing is None:
            continue
        if reason is None and not math.isfinite(crossing.entry_m_msl):
            reason_here: str | None = NO_GPS_AT_ENTRY
        else:
            reason_here = reason
        if reason_here is not None:
            outcomes.append((section.name, reason_here))
            continue
        seconds = crossing.exit_utc_s - crossing.entry_utc_s
        outcomes.append(
            (
                section.name,
                Crossing(
                    flight_id=row.flight_id,
                    day=row.day,
                    entry_m_msl=crossing.entry_m_msl,
                    last_climb_top_m_msl=_last_climb_top(climbs, crossing.entry_utc_s),
                    speed_kmh=section.length_m / seconds * 3.6,
                    entry_utc_s=crossing.entry_utc_s,
                    exit_utc_s=crossing.exit_utc_s,
                ),
            )
        )
    return outcomes


def _exclusion(row: _FlightRow, datum_unknown: bool) -> str | None:
    """One reason per flight; altitude uncertain implies not reliable, so it is named first."""
    if row.altitude_uncertain:
        return ALTITUDE_UNCERTAIN
    if not row.reliable:
        return NOT_RELIABLE
    if datum_unknown:
        return DATUM_UNKNOWN
    return None


def _count(counts: dict[str, int], reason: str) -> None:
    counts[reason] = counts.get(reason, 0) + 1


def _read_db(path: Path) -> tuple[list[_FlightRow], dict[str, list[tuple[float, float]]]]:
    with duckdb.connect(str(path), read_only=True) as con:
        flights = con.execute(
            "SELECT flight_id, file, day, reliable, altitude_uncertain, qnh_hpa FROM flights "
            "WHERE wingspan_m = ? ORDER BY flight_id, file",
            [WINGSPAN_M],
        ).fetchall()
        climb_rows = con.execute(
            "SELECT flight_id, start_utc_s, top_gps_m FROM climbs ORDER BY flight_id, start_utc_s"
        ).fetchall()
    rows = [
        _FlightRow(str(f[0]), str(f[1]), f[2], bool(f[3]), bool(f[4]), _float_or_none(f[5]))
        for f in flights
    ]
    climbs: dict[str, list[tuple[float, float]]] = {}
    for flight, start_s, top in climb_rows:
        climbs.setdefault(str(flight), []).append((float(start_s), _float_or_nan(top)))
    return rows, climbs


def _float_or_none(value: object) -> float | None:
    if isinstance(value, int | float) and math.isfinite(value):
        return float(value)
    return None


def _float_or_nan(value: object) -> float:
    number = _float_or_none(value)
    return math.nan if number is None else number


def _open_log(inbox: Path, file: str) -> tuple[str, Track | None]:
    path = inbox / file
    if not path.resolve().is_relative_to(inbox.resolve()) or not path.is_file():
        return LOG_MISSING, None
    try:
        return "", read_track(path)
    except IgcError:
        return UNREADABLE_LOG, None


def _last_climb_top(climbs: list[tuple[float, float]], entry_utc_s: float) -> float | None:
    before = [top for start_s, top in climbs if start_s <= entry_utc_s]
    if not before or not math.isfinite(before[-1]):
        return None
    return before[-1]


def _project(section: Section, track: Track) -> tuple[FloatArray, FloatArray, float]:
    """(along_m, cross_m, length_m) on a flat projection centred on the section start."""
    scale_y = math.radians(1.0) * 6_371_000.0
    scale_x = scale_y * math.cos(math.radians(section.start_lat))
    ex = (section.end_lon - section.start_lon) * scale_x
    ey = (section.end_lat - section.start_lat) * scale_y
    length = math.hypot(ex, ey)
    ux, uy = ex / length, ey / length
    x = (track.lon_deg - section.start_lon) * scale_x
    y = (track.lat_deg - section.start_lat) * scale_y
    along: FloatArray = x * ux + y * uy
    cross: FloatArray = x * uy - y * ux
    return along, cross, length


def find_pass(section: Section, track: Track, gps_m_msl: FloatArray) -> _Pass | None:
    """First crossing start -> end by the rule in the module docstring, or None."""
    along, cross, length = _project(section, track)
    t = track.t_s
    inside = np.abs(cross) <= section.corridor_km * 500.0
    behind = inside & (along < 0)
    done = np.flatnonzero(inside & (along >= length))
    if not len(done):
        return None
    starts = np.flatnonzero(
        behind[:-1] & inside[1:] & (along[1:] >= 0) & (along[1:] <= ENTRY_WINDOW_SHARE * length)
    )
    for before in starts:
        entry = int(before) + 1
        after = np.searchsorted(done, entry)
        if after == len(done):
            return None
        exit_ = int(done[after])
        if behind[entry:exit_].any():
            continue  # went back behind the start; a later entry counts
        inside_times = t[entry : exit_ + 1][inside[entry : exit_ + 1]]
        if len(inside_times) > 1 and float(np.diff(inside_times).max()) > MAX_OUTSIDE_S:
            continue
        f_in = _fraction(along[entry - 1], along[entry], 0.0)
        f_out = _fraction(along[exit_ - 1], along[exit_], length)
        entry_t = float(t[entry - 1] + f_in * (t[entry] - t[entry - 1]))
        exit_t = float(t[exit_ - 1] + f_out * (t[exit_] - t[exit_ - 1]))
        height = float(gps_m_msl[entry - 1] + f_in * (gps_m_msl[entry] - gps_m_msl[entry - 1]))
        if exit_t > entry_t:
            return _Pass(entry_t, exit_t, height)
    return None


def _fraction(a: float, b: float, target: float) -> float:
    if b == a:
        return 1.0
    return float(min(1.0, max(0.0, (target - a) / (b - a))))


def _summarise(crossings: list[Crossing], excluded: dict[str, int]) -> Observed:
    n = len(crossings)
    if n == 0:
        return Observed([], 0, 0, None, None, True, dict(sorted(excluded.items())))
    fastest = sorted(crossings, key=lambda c: (-c.speed_kmh, c.flight_id))[: math.ceil(n / 3)]
    tops = [c.last_climb_top_m_msl for c in fastest if c.last_climb_top_m_msl is not None]
    return Observed(
        crossings=sorted(crossings, key=lambda c: (c.day, c.flight_id)),
        n_flights=n,
        n_days=len({c.day for c in crossings}),
        fast_entry_m_msl=statistics.median(c.entry_m_msl for c in fastest),
        band_top_m_msl=statistics.median(tops) if tops else None,
        weak=n < WEAK_BELOW_FLIGHTS,
        excluded=dict(sorted(excluded.items())),
    )
