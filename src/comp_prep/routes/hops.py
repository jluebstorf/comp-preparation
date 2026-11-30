"""Glides from one climb to the next (spec 005, AC4): the raw material of the routes.

A hop starts where a climb of at least ``min_climb_gain_m`` ends and ends where the next such
climb starts (smaller climbs and turns in between belong to the glide). Only hops after the
pilot's start count; without a known start a flight gives no hops (never claimed as on task).
The path is resampled to a fixed number of points evenly spaced along the flown distance, so
that hops of different pilots can be compared point by point. Heights are GPS heights above
sea level from trusted logs only (ADR-0011), else None.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from datetime import date

import numpy as np

from comp_prep.flights.igc import FloatArray, Track
from comp_prep.routes.inputs import ClimbRow

Point = tuple[float, float]  # (lat, lon)


@dataclass(frozen=True)
class Hop:
    flight_id: str
    day: date
    fast: bool
    from_climb: ClimbRow
    to_climb: ClimbRow
    start_utc_s: float  # end of the first climb
    end_utc_s: float  # start of the next climb
    path: tuple[Point, ...]  # resampled flown path, first point = start
    start_m_msl: float | None  # GPS height at the start (trusted logs only)
    arrival_m_msl: float | None  # GPS height at the arrival (trusted logs only)


def resample(lats: FloatArray, lons: FloatArray, n: int) -> tuple[Point, ...] | None:
    """``n`` points evenly spaced along the path; None if it has fewer than two distinct
    positions."""
    if len(lats) < 2:
        return None
    scale_y = math.radians(1.0) * 6_371_000.0
    scale_x = scale_y * math.cos(math.radians(float(lats[0])))
    steps = np.hypot(np.diff(lats) * scale_y, np.diff(lons) * scale_x)
    along = np.concatenate([[0.0], np.cumsum(steps)])
    if along[-1] <= 0:
        return None
    targets = np.linspace(0.0, along[-1], n)
    lat_i = np.interp(targets, along, lats)
    lon_i = np.interp(targets, along, lons)
    return tuple((float(a), float(b)) for a, b in zip(lat_i, lon_i, strict=True))


def _height_at(t: FloatArray, gps: FloatArray, when: float) -> float | None:
    ok = np.isfinite(gps)
    if not ok.any():
        return None
    i = int(np.argmin(np.abs(np.where(ok, t, np.inf) - when)))
    if abs(float(t[i]) - when) > 60.0:  # no GPS height within a minute: unknown
        return None
    return float(gps[i])


def extract_hops(
    *,
    flight_id: str,
    day: date,
    fast: bool,
    start_utc_s: float | None,
    climbs: list[ClimbRow],
    track: Track,
    gps: FloatArray | None,
    path_points: int,
) -> list[Hop]:
    """``climbs``: the flight's climbs of at least the minimum gain, in time order."""
    if start_utc_s is None:
        return []
    t = track.t_s
    hops = []
    on_task = [c for c in climbs if c.start_utc_s >= start_utc_s]
    for a, b in itertools.pairwise(on_task):
        mask = (t >= a.end_utc_s) & (t <= b.start_utc_s)
        path = resample(track.lat_deg[mask], track.lon_deg[mask], path_points)
        if path is None:
            continue
        hops.append(
            Hop(
                flight_id=flight_id,
                day=day,
                fast=fast,
                from_climb=a,
                to_climb=b,
                start_utc_s=a.end_utc_s,
                end_utc_s=b.start_utc_s,
                path=path,
                start_m_msl=None if gps is None else _height_at(t, gps, a.end_utc_s),
                arrival_m_msl=None if gps is None else _height_at(t, gps, b.start_utc_s),
            )
        )
    return hops
