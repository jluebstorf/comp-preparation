"""Day values from many flights: wind per height band and time window, and climb tops.

Every value carries the number of climbs behind it. Fewer than ``WEAK_SAMPLE`` climbs is marked
weak; wind whose directions disagree is marked variable. Climb tops are a lower bound for cloud
base, never "cloudbase".
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date

import numpy as np

from comp_prep.flights.phases import Climb

LOCAL_UTC_OFFSET_H = 2  # Italian summer time (CEST); Rieti competitions are in August
BAND_M = 500
WINDOW_H = 2
WEAK_SAMPLE = 3
VARIABLE_STEADINESS = 0.5
MIN_TOP_GAIN_M = 100.0


@dataclass(frozen=True)
class DatedClimb:
    day: date
    climb: Climb
    flight_id: str = ""


@dataclass(frozen=True)
class DayWind:
    day: date
    band_low_m: int
    window_start_local_h: int
    wind_from_deg: float
    wind_kmh: float
    steadiness: float
    n_climbs: int
    n_flights: int = 1

    @property
    def weak(self) -> bool:
        return self.n_climbs < WEAK_SAMPLE or self.n_flights < 2

    @property
    def variable(self) -> bool:
        return self.steadiness < VARIABLE_STEADINESS


@dataclass(frozen=True)
class DayClimbTops:
    day: date
    window_start_local_h: int
    median_top_m: float
    top10_m: float
    n_climbs: int
    n_flights: int = 1

    @property
    def weak(self) -> bool:
        return self.n_climbs < WEAK_SAMPLE or self.n_flights < 2


def local_hour(t_utc_s: float) -> float:
    return (t_utc_s / 3600.0 + LOCAL_UTC_OFFSET_H) % 24


def _window(t_utc_s: float) -> int:
    return int(local_hour(t_utc_s) // WINDOW_H * WINDOW_H)


def day_winds(climbs: list[DatedClimb]) -> list[DayWind]:
    groups: dict[tuple[date, int, int], list[Climb]] = defaultdict(list)
    flights: dict[tuple[date, int, int], set[str]] = defaultdict(set)
    for item in climbs:
        c = item.climb
        if c.wind_kmh is None or c.wind_from_deg is None or not math.isfinite(c.mean_alt_m):
            continue
        key = (item.day, int(c.mean_alt_m // BAND_M * BAND_M), _window(c.start_s))
        groups[key].append(c)
        flights[key].add(item.flight_id)
    result = []
    for (day, band, window), members in sorted(groups.items()):
        weights = np.array([c.duration_s for c in members])
        speed = np.array([c.wind_kmh for c in members], dtype=float)
        toward = np.radians([(c.wind_from_deg or 0.0) + 180.0 for c in members])
        vx = float(np.average(speed * np.sin(toward), weights=weights))
        vy = float(np.average(speed * np.cos(toward), weights=weights))
        mean_speed = float(np.average(speed, weights=weights))
        magnitude = math.hypot(vx, vy)
        result.append(
            DayWind(
                day=day,
                band_low_m=band,
                window_start_local_h=window,
                wind_from_deg=(math.degrees(math.atan2(vx, vy)) + 180.0) % 360.0,
                wind_kmh=magnitude,
                steadiness=magnitude / mean_speed if mean_speed > 0 else 0.0,
                n_climbs=len(members),
                n_flights=len(flights[(day, band, window)]),
            )
        )
    return result


def day_climb_tops(climbs: list[DatedClimb]) -> list[DayClimbTops]:
    groups: dict[tuple[date, int], list[float]] = defaultdict(list)
    flights: dict[tuple[date, int], set[str]] = defaultdict(set)
    for item in climbs:
        c = item.climb
        if math.isfinite(c.gain_m) and c.gain_m >= MIN_TOP_GAIN_M and math.isfinite(c.top_m):
            groups[(item.day, _window(c.start_s))].append(c.top_m)
            flights[(item.day, _window(c.start_s))].add(item.flight_id)
    return [
        DayClimbTops(
            day=day,
            window_start_local_h=window,
            median_top_m=float(np.median(tops)),
            top10_m=float(np.percentile(tops, 90)),
            n_climbs=len(tops),
            n_flights=len(flights[(day, window)]),
        )
        for (day, window), tops in sorted(groups.items())
    ]


def compass(deg: float) -> str:
    points = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    return points[int((deg % 360) / 45.0 + 0.5) % 8]
