"""What one 15 m flight contributes to the maps (spec 005, AC1-AC3).

- **Traffic**: the grid cells of every fix inside a glide (from the flight database), after the
  pilot's start (or after release if the start is unknown), between takeoff and landing.
- **End of flight** (only for flights that did not finish): the landing position (the log at
  the landing found by ``flight_window``). More than ``airfield_radius_m`` from every airfield ->
  outlanding; near an airfield that is not the one it took off from -> landed at an airfield;
  otherwise it came home and is no event. ``run`` also drops landings at the home airfield of
  the competition (logs that start after takeoff have no reliable takeoff position).
- **Engine save**: an engine signal after the pilot's start (after release if the start is
  unknown) and before landing, lasting at least ``engine_min_s`` and gaining at least
  ``engine_min_gain_m``; placed where the engine started. Signals starting within
  ``ENGINE_MERGE_S`` of the end of the previous counted one are the same save (engine on/off).
- **Low point** before each climb of at least ``min_climb_gain_m`` after release: the lowest GPS
  height from ``low_point_before_s`` before the climb start to its first minute. Whether it is a
  low save (valley floor, distance to airfields) is decided in ``maps``.

All heights are GPS heights above sea level (ADR-0011). A log whose altitude is not checked
(not reliable, altitude uncertain) or whose GPS datum is unknown gives no heights at all
(ADR-0011 condition 1, as in ``cards.observed``): no low points, climb tops "unknown"; its
positions still count for traffic, thermals and events.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date

import numpy as np

from comp_prep.flights.altitude import DATUM_UNKNOWN_NOTE, altitude_msl
from comp_prep.flights.igc import Track
from comp_prep.flights.phases import flight_window
from comp_prep.geo.geometry import bearing_deg, distance_m
from comp_prep.geo.safety import AirfieldPosition
from comp_prep.routes.grid import Cell, Grid
from comp_prep.routes.hops import Hop, extract_hops
from comp_prep.routes.inputs import ClimbRow, FlightInput
from comp_prep.routes.settings import Settings

CLIMB_FIRST_MINUTE_S = 60.0
ENGINE_MERGE_S = 900.0

OUTLANDING = "outlanding"
ENGINE_SAVE = "engine save"
AIRFIELD_LANDING = "landed at an airfield"
LOW_SAVE = "low save"


@dataclass(frozen=True)
class Event:
    kind: str
    day: date
    lat_deg: float
    lon_deg: float
    detail: str  # plain words, e.g. "last climb ended at 1650 m, 6 km NE of the landing"
    height_m: float | None = None  # low save: height above the valley floor
    place: str | None = None  # landed at an airfield: its name
    utc_s: float = math.nan  # when it happened (landing, engine start); for the routes
    flight_id: str = ""  # internal only (routes: which flight failed); never written out


@dataclass(frozen=True)
class LowPoint:
    day: date
    lat_deg: float
    lon_deg: float
    gps_m_msl: float
    climb_gain_m: float
    climb_minutes: float
    utc_s: float = math.nan  # time of the low point


@dataclass
class FlightResult:
    traffic: set[Cell] = field(default_factory=set)
    events: list[Event] = field(default_factory=list)
    low_points: list[LowPoint] = field(default_factory=list)
    climbs_after_release: list[ClimbRow] = field(default_factory=list)
    takeoff_airfield: str | None = None  # within the airfield radius of the takeoff
    heights_used: bool = True  # False: altitude not checked or GPS datum unknown (ADR-0011)
    low_points_without_gps: int = 0  # climbs whose low point has no GPS height (not judged)
    hops: list[Hop] = field(default_factory=list)  # glides from climb to climb after the start


class NoFlightInLogError(ValueError):
    """The log has no takeoff and landing."""


def nearest_airfield(
    lat: float, lon: float, airfields: list[AirfieldPosition]
) -> tuple[float, AirfieldPosition | None]:
    best: tuple[float, AirfieldPosition | None] = (math.inf, None)
    for airfield in airfields:
        d = distance_m(lat, lon, airfield.lat_deg, airfield.lon_deg)
        if d < best[0]:
            best = (d, airfield)
    return best


def analyse_flight(
    flight: FlightInput,
    track: Track,
    airfields: list[AirfieldPosition],
    grid: Grid,
    settings: Settings,
) -> FlightResult:
    window = flight_window(track)
    if window is None:
        raise NoFlightInLogError("no takeoff and landing found in the log")
    takeoff, landing, _ = window
    t = track.t_s
    takeoff_s, landing_s = float(t[takeoff]), float(t[landing])
    release_s = flight.release_utc_s if flight.release_utc_s is not None else takeoff_s
    result = FlightResult()
    t_lat, t_lon = float(track.lat_deg[takeoff]), float(track.lon_deg[takeoff])
    if math.isfinite(t_lat) and math.isfinite(t_lon):
        distance, airfield = nearest_airfield(t_lat, t_lon, airfields)
        if airfield is not None and distance <= settings.airfield_radius_m:
            result.takeoff_airfield = airfield.name
    result.traffic = _traffic(flight, track, grid, max(release_s, takeoff_s), landing_s)
    altitude = altitude_msl(track, flight.qnh_hpa, takeoff)
    result.heights_used = flight.altitude_checked and DATUM_UNKNOWN_NOTE not in altitude.notes
    climbs = flight.climbs
    if not result.heights_used:
        climbs = [replace(c, top_gps_m=math.nan) for c in climbs]
    if not flight.finished:
        event = _flight_end(flight, climbs, track, takeoff, landing, airfields, settings)
        if event is not None:
            result.events.append(event)
    begin_s = flight.start_utc_s if flight.start_utc_s is not None else release_s
    result.events.extend(_engine_saves(flight, track, begin_s, landing_s, settings))
    seen: set[float] = set()
    for climb in climbs:
        if climb.start_utc_s < release_s or climb.start_utc_s > landing_s:
            continue
        if climb.gain_m < settings.min_climb_gain_m:
            continue
        result.climbs_after_release.append(climb)
        if not result.heights_used:
            continue
        low = _low_point(flight.day, track, altitude.alt_gps_m_msl, climb,
                         settings.low_point_before_s)  # fmt: skip
        if low is None:
            result.low_points_without_gps += 1
        elif low.utc_s not in seen:  # two climbs close together share one low point
            seen.add(low.utc_s)
            result.low_points.append(low)
    result.hops = extract_hops(
        flight_id=flight.flight_id,
        day=flight.day,
        fast=flight.fast,
        start_utc_s=flight.start_utc_s,
        climbs=result.climbs_after_release,
        track=track,
        gps=altitude.alt_gps_m_msl if result.heights_used else None,
        path_points=settings.path_points,
    )
    return result


def _traffic(
    flight: FlightInput, track: Track, grid: Grid, release_s: float, landing_s: float
) -> set[Cell]:
    t = track.t_s
    begin = flight.start_utc_s if flight.start_utc_s is not None else release_s
    gliding = np.zeros(t.shape, dtype=bool)
    for start, end in flight.glides:
        gliding |= (t >= start) & (t <= end)
    use = gliding & (t >= begin) & (t <= landing_s)
    return grid.cells(track.lat_deg[use], track.lon_deg[use])


def _flight_end(
    flight: FlightInput,
    climbs: list[ClimbRow],
    track: Track,
    takeoff: int,
    landing: int,
    airfields: list[AirfieldPosition],
    settings: Settings,
) -> Event | None:
    lat, lon = float(track.lat_deg[landing]), float(track.lon_deg[landing])
    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise NoFlightInLogError("the landing has no position")
    distance, airfield = nearest_airfield(lat, lon, airfields)
    if airfield is not None and distance <= settings.airfield_radius_m:
        home = distance_m(
            float(track.lat_deg[takeoff]), float(track.lon_deg[takeoff]),
            airfield.lat_deg, airfield.lon_deg,
        )  # fmt: skip
        if home <= settings.airfield_radius_m:
            return None  # came home
        return Event(AIRFIELD_LANDING, flight.day, lat, lon, f"landed at {airfield.name}",
                     place=airfield.name, utc_s=float(track.t_s[landing]),
                     flight_id=flight.flight_id)  # fmt: skip
    return Event(OUTLANDING, flight.day, lat, lon, _last_climb(climbs, track, landing, settings),
                 utc_s=float(track.t_s[landing]), flight_id=flight.flight_id)  # fmt: skip


def _last_climb(climbs: list[ClimbRow], track: Track, landing: int, settings: Settings) -> str:
    landing_s = float(track.t_s[landing])
    before = [c for c in climbs
              if c.end_utc_s <= landing_s and c.gain_m >= settings.min_climb_gain_m]  # fmt: skip
    if not before:
        return "no climb before the landing"
    last = before[-1]
    lat, lon = float(track.lat_deg[landing]), float(track.lon_deg[landing])
    km = distance_m(lat, lon, last.lat_deg, last.lon_deg) / 1000
    top = "unknown height" if math.isnan(last.top_gps_m) else f"{last.top_gps_m:.0f} m"
    if km < 1:
        return f"last climb ended at {top}, near the landing"
    where = _compass(bearing_deg(lat, lon, last.lat_deg, last.lon_deg))
    return f"last climb ended at {top}, {km:.0f} km {where} of the landing"


def _compass(bearing: float) -> str:
    points = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
    return points[round(bearing % 360 / 45) % 8]


def _engine_saves(
    flight: FlightInput, track: Track, begin_s: float, landing_s: float, settings: Settings
) -> list[Event]:
    events = []
    last_end = -math.inf
    for run in flight.engine:
        if run.start_utc_s < begin_s or run.start_utc_s > landing_s:
            continue
        if run.end_utc_s - run.start_utc_s < settings.engine_min_s:
            continue
        if run.alt_end_m - run.alt_start_m < settings.engine_min_gain_m:
            continue
        merged = run.start_utc_s - last_end <= ENGINE_MERGE_S
        last_end = run.end_utc_s
        if merged:
            continue
        i = int(np.argmin(np.abs(track.t_s - run.start_utc_s)))
        lat, lon = float(track.lat_deg[i]), float(track.lon_deg[i])
        if not (math.isfinite(lat) and math.isfinite(lon)):
            # read_track keeps only fixes with a position, so this means a bug: never drop a
            # danger event silently (the flight is counted as "could not be analysed").
            raise ValueError("engine save without a position")
        minutes = (run.end_utc_s - run.start_utc_s) / 60
        events.append(
            Event(
                ENGINE_SAVE,
                flight.day,
                lat,
                lon,
                f"engine for {minutes:.0f} min, +{run.alt_end_m - run.alt_start_m:.0f} m",
                utc_s=run.start_utc_s,
                flight_id=flight.flight_id,
            )
        )
    return events


def _low_point(
    day: date, track: Track, gps: np.ndarray, climb: ClimbRow, before_s: float
) -> LowPoint | None:
    t = track.t_s
    mask = (t >= climb.start_utc_s - before_s) & (t <= climb.start_utc_s + CLIMB_FIRST_MINUTE_S)
    mask &= np.isfinite(gps) & np.isfinite(track.lat_deg) & np.isfinite(track.lon_deg)
    idx = np.flatnonzero(mask)
    if not len(idx):
        return None
    i = int(idx[np.argmin(gps[idx])])
    return LowPoint(day, float(track.lat_deg[i]), float(track.lon_deg[i]), float(gps[i]),
                    climb.gain_m, (climb.end_utc_s - climb.start_utc_s) / 60,
                    float(t[i]))  # fmt: skip
