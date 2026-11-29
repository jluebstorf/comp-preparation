"""Split a flight into climbs (sustained circling) and glides (straight flight between them).

Thresholds are chosen for gliders and checked on real Rieti flights (CIM 2026 task 10); they are
fixed by tests. All heights are m MSL, speeds km/h, climb rates m/s.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from comp_prep.flights.igc import FloatArray, Track

EARTH_RADIUS_M = 6_371_000.0
TAKEOFF_SPEED_MPS = 12.0  # sustained ground speed that means "flying"
LANDED_SPEED_MPS = 5.0
MOVING_FOR_S = 30.0
STOPPED_FOR_S = 60.0
MIN_TOW_GAIN_M = 200.0
ENGINE_LEVEL = 500.0  # ENL / MOP on a 0-999 scale; above this the engine is running
ENGINE_FOR_S = 10.0
ENGINE_MARGIN_S = 30.0
# Engine-noise signals that end shortly before landing, close to landing height and without a
# climb are airbrake / landing-roll noise (seen in real Rieti logs). Anything else is kept.
LANDING_NOISE_M = 150.0
LANDING_NOISE_S = 180.0
ENGINE_CLIMB_M = 50.0
MIN_SEPARATE_FLIGHT_S = 300.0
LANDED_MAX_ALT_CHANGE_M = 20.0  # a frozen GPS position in flight is not a landing
TURN_RATE_DEG_S = 6.0  # a 60 s circle is 6 deg/s; straight flight with corrections stays below
TURN_SMOOTH_S = 10.0
MIN_CIRCLING_S = 20.0
MERGE_GAP_S = 15.0
MIN_GLIDE_LOSS_M = 20.0
WIND_MIN_TURN_DEG = 720.0  # two full circles before a drift is trusted


@dataclass(frozen=True)
class EngineRun:
    start_s: float
    end_s: float
    alt_start_m: float
    alt_end_m: float


@dataclass(frozen=True)
class Climb:
    start_s: float
    end_s: float
    lat_deg: float
    lon_deg: float
    base_m: float
    top_m: float
    top_gps_m: float
    gain_m: float
    climb_mps: float
    mean_alt_m: float
    total_turn_deg: float
    wind_from_deg: float | None
    wind_kmh: float | None

    @property
    def duration_s(self) -> float:
        return self.end_s - self.start_s


@dataclass(frozen=True)
class Glide:
    start_s: float
    end_s: float
    start_lat_deg: float
    start_lon_deg: float
    end_lat_deg: float
    end_lon_deg: float
    alt_start_m: float
    alt_end_m: float
    distance_km: float
    glide_ratio: float | None
    speed_kmh: float

    @property
    def height_lost_m(self) -> float:
        return self.alt_start_m - self.alt_end_m


@dataclass(frozen=True)
class FlightPhases:
    takeoff_s: float
    release_s: float
    landing_s: float
    engine_runs: tuple[EngineRun, ...]
    climbs: tuple[Climb, ...]
    glides: tuple[Glide, ...]
    release_found: bool = True
    flights_in_log: int = 1

    @property
    def problems(self) -> tuple[str, ...]:
        found = []
        if not self.release_found:
            found.append("release from tow not found; tow may be counted as flight")
        if self.flights_in_log > 1:
            found.append(f"{self.flights_in_log} separate flights in the log; the longest is used")
        return tuple(found)


# --- geometry -----------------------------------------------------------------------------------


def step_distances_m(lat: FloatArray, lon: FloatArray) -> FloatArray:
    """Haversine distance between consecutive fixes; first element 0."""
    la, lo = np.radians(lat), np.radians(lon)
    dla, dlo = np.diff(la), np.diff(lo)
    a = np.sin(dla / 2) ** 2 + np.cos(la[:-1]) * np.cos(la[1:]) * np.sin(dlo / 2) ** 2
    return np.concatenate(([0.0], 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.minimum(a, 1.0)))))


def bearings_deg(lat: FloatArray, lon: FloatArray) -> FloatArray:
    """Bearing of each step (deg from north); first element repeats the second."""
    la, lo = np.radians(lat), np.radians(lon)
    dlo = np.diff(lo)
    x = np.sin(dlo) * np.cos(la[1:])
    y = np.cos(la[:-1]) * np.sin(la[1:]) - np.sin(la[:-1]) * np.cos(la[1:]) * np.cos(dlo)
    b = np.degrees(np.arctan2(x, y))
    return np.concatenate(([b[0] if len(b) else 0.0], b))


def _window_mean(t: FloatArray, values: FloatArray, window_s: float) -> FloatArray:
    """Mean of ``values`` over the time window centred on each fix."""
    cumulative = np.concatenate(([0.0], np.cumsum(values)))
    lo = np.searchsorted(t, t - window_s / 2, side="left")
    hi = np.searchsorted(t, t + window_s / 2, side="right")
    counts = np.maximum(hi - lo, 1)
    result: FloatArray = (cumulative[hi] - cumulative[lo]) / counts
    return result


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Index ranges [start, end] (inclusive) where mask is True."""
    if not mask.any():
        return []
    padded = np.concatenate(([False], mask, [False]))
    edges = np.flatnonzero(np.diff(padded.astype(np.int8)))
    return [(int(edges[i]), int(edges[i + 1]) - 1) for i in range(0, len(edges), 2)]


# --- phases ---------------------------------------------------------------------------------------


def _ground_speed(track: Track) -> FloatArray:
    dt = np.diff(track.t_s, prepend=track.t_s[0] - 1)
    return step_distances_m(track.lat_deg, track.lon_deg) / np.maximum(dt, 1.0)


def _altitude_steady(t: FloatArray, alt: FloatArray, window_s: float) -> np.ndarray:
    """True where the raw altitude changes less than LANDED_MAX_ALT_CHANGE_M over the window."""
    filled = alt.copy()
    good = np.isfinite(filled)
    if not good.any():
        return np.ones(len(t), dtype=bool)
    filled[~good] = np.interp(t[~good], t[good], filled[good])
    lo = np.searchsorted(t, t - window_s / 2, side="left")
    hi = np.minimum(np.searchsorted(t, t + window_s / 2, side="right") - 1, len(t) - 1)
    steady: np.ndarray = np.abs(filled[hi] - filled[lo]) < LANDED_MAX_ALT_CHANGE_M
    return steady


def flight_window(track: Track) -> tuple[int, int, int] | None:
    """(takeoff index, landing index, number of flights in the log). With several flights (a
    relight, or the logger running while driving) the longest one is used. A stop only counts
    as landing if the altitude is steady too, so a frozen GPS position in flight is not one."""
    t = track.t_s
    speed = _ground_speed(track)
    raw_alt = track.alt_pressure_m if np.isfinite(track.alt_pressure_m).any() else track.alt_gps_m
    moving = _window_mean(t, speed, MOVING_FOR_S) > TAKEOFF_SPEED_MPS
    stopped = (_window_mean(t, speed, STOPPED_FOR_S) < LANDED_SPEED_MPS) & _altitude_steady(
        t, raw_alt, STOPPED_FOR_S
    )
    flights: list[tuple[int, int]] = []
    for a, b in _runs(moving):
        if t[b] - t[a] < MOVING_FOR_S or (flights and a <= flights[-1][1]):
            continue
        after = np.flatnonzero(stopped[a:])
        end = a + int(after[0]) if len(after) else len(t) - 1
        flights.append((a, max(end, a)))
    if not flights:
        return None
    start, end = max(flights, key=lambda f: t[f[1]] - t[f[0]])
    separate = sum(1 for a, b in flights if t[b] - t[a] >= MIN_SEPARATE_FLIGHT_S)
    return start, end, max(separate, 1)


def _release_index(
    t: FloatArray, alt: FloatArray, turning: np.ndarray, start: int, end: int
) -> tuple[int, bool]:
    """End of the tow: after gaining at least MIN_TOW_GAIN_M, the first sink or the first turn
    (pilots often release in lift and start circling straight away). (index, found)."""
    finite = np.flatnonzero(np.isfinite(alt[start : end + 1]))
    if not len(finite):
        return start, False
    base = alt[start + int(finite[0])]
    vario = np.gradient(_window_mean(t, np.nan_to_num(alt, nan=base), 20.0), t)
    for i in range(start, end):
        if alt[i] - base >= MIN_TOW_GAIN_M and (vario[i] < 0 or turning[i]):
            return i, True
    return start, False


def engine_runs(track: Track, alt: FloatArray) -> list[EngineRun]:
    """Periods where the engine noise (ENL) or engine sensor (MOP) is high. On some turbo and jet
    gliders MOP also shows short 'active' periods without the engine running, so these are
    reported as 'engine sensor active' and excluded from climbs and glides to be safe."""
    level = np.zeros_like(track.t_s)
    for sensor in (track.enl, track.mop):
        if sensor is not None:
            level = np.fmax(level, np.nan_to_num(sensor))
    running = _window_mean(track.t_s, (level > ENGINE_LEVEL).astype(float), ENGINE_FOR_S) > 0.5
    runs = []
    for a, b in _runs(running):
        if track.t_s[b] - track.t_s[a] >= ENGINE_FOR_S:
            runs.append(EngineRun(track.t_s[a], track.t_s[b], float(alt[a]), float(alt[b])))
    return runs


def split_flight(
    track: Track, alt: FloatArray, alt_gps: FloatArray | None = None
) -> FlightPhases | None:
    """None if no flight is found in the log (e.g. the glider never left the ground)."""
    t = track.t_s
    window = flight_window(track)
    if window is None:
        return None
    start, end, flights_in_log = window
    heading = bearings_deg(track.lat_deg, track.lon_deg)
    dt = np.maximum(np.diff(t, prepend=t[0] - 1), 1.0)
    turn = (np.diff(heading, prepend=heading[0]) + 180.0) % 360.0 - 180.0
    rate = _window_mean(t, turn / dt, TURN_SMOOTH_S)
    turning = np.abs(rate) >= TURN_RATE_DEG_S
    release, release_found = _release_index(t, alt, turning, start, end)
    # Only engine signals between release and landing matter (tow-plane noise, ground noise).
    tail = alt[max(start, end - 30) : end + 1]
    landing_alt = float(np.nanmedian(tail)) if np.isfinite(tail).any() else math.nan
    engines = [
        run
        for run in engine_runs(track, alt)
        if run.end_s > t[release]
        and run.start_s < t[end]
        and not _landing_noise(run, float(t[end]), landing_alt)
    ]
    usable = np.zeros(len(t), dtype=bool)
    usable[release : end + 1] = True
    for run in engines:
        usable &= ~((t >= run.start_s - ENGINE_MARGIN_S) & (t <= run.end_s + ENGINE_MARGIN_S))
    circling = _circling_segments(t, turning)
    climbs: list[Climb] = []
    glides: list[Glide] = []
    for part_start, part_end in _runs(usable):
        segments = [
            (max(a, part_start), min(b, part_end))
            for a, b in circling
            if b > part_start and a < part_end
        ]
        segments = [(a, b) for a, b in segments if t[b] - t[a] >= MIN_CIRCLING_S]
        gps = alt if alt_gps is None else alt_gps
        climbs += [_climb(track, alt, gps, turn, a, b) for a, b in segments]
        cursor = part_start
        for a, b in [*segments, (part_end, part_end)]:
            if a - cursor >= 2:
                glides.append(_glide(track, alt, cursor, a))
            cursor = b
    return FlightPhases(
        float(t[start]),
        float(t[release]),
        float(t[end]),
        tuple(engines),
        tuple(climbs),
        tuple(glides),
        release_found=release_found,
        flights_in_log=flights_in_log,
    )


def _landing_noise(run: EngineRun, landing_s: float, landing_alt: float) -> bool:
    """Noise from airbrakes or the landing roll: ends shortly before landing, starts close to
    landing height and does not climb. Unknown heights are never treated as noise."""
    values = (run.alt_start_m, run.alt_end_m, landing_alt)
    if not all(math.isfinite(v) for v in values):
        return False
    return (
        landing_s - run.end_s <= LANDING_NOISE_S
        and run.alt_start_m - landing_alt <= LANDING_NOISE_M
        and run.alt_end_m - run.alt_start_m < ENGINE_CLIMB_M
    )


def _circling_segments(t: FloatArray, turning: np.ndarray) -> list[tuple[int, int]]:
    merged: list[list[int]] = []
    for a, b in _runs(turning):
        if merged and t[a] - t[merged[-1][1]] <= MERGE_GAP_S:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    return [(a, b) for a, b in merged if t[b] - t[a] >= MIN_CIRCLING_S]


def _climb(
    track: Track, alt: FloatArray, gps: FloatArray, turn: FloatArray, a: int, b: int
) -> Climb:
    t = track.t_s
    duration = float(t[b] - t[a])
    gain = float(alt[b] - alt[a])
    total_turn = float(np.abs(np.sum(turn[a + 1 : b + 1])))
    wind_from, wind_kmh = _circling_wind(track, a, b, total_turn)
    return Climb(
        start_s=float(t[a]),
        end_s=float(t[b]),
        lat_deg=float(np.mean(track.lat_deg[a : b + 1])),
        lon_deg=float(np.mean(track.lon_deg[a : b + 1])),
        base_m=float(alt[a]),
        top_m=float(np.nanmax(alt[a : b + 1])) if np.isfinite(alt[a : b + 1]).any() else math.nan,
        top_gps_m=float(np.nanmax(gps[a : b + 1]))
        if np.isfinite(gps[a : b + 1]).any()
        else math.nan,
        gain_m=gain,
        climb_mps=gain / duration if duration > 0 else 0.0,
        mean_alt_m=float(np.nanmean(alt[a : b + 1]))
        if np.isfinite(alt[a : b + 1]).any()
        else math.nan,
        total_turn_deg=total_turn,
        wind_from_deg=wind_from,
        wind_kmh=wind_kmh,
    )


WIND_MIN_AIRSPEED_MPS = 15.0
WIND_MAX_AIRSPEED_MPS = 45.0
WIND_MAX_RESIDUAL_MPS = 3.0


def _circling_wind(
    track: Track, a: int, b: int, total_turn: float
) -> tuple[float | None, float | None]:
    """Wind from circling: in steady circling at constant airspeed, the ground-speed vectors
    lie on a circle whose centre is the wind (the method flight computers use). A fit is only
    trusted after two full circles, with a plausible airspeed (circle radius) and a small
    scatter; otherwise no wind is given for this climb."""
    if total_turn < WIND_MIN_TURN_DEG or b - a < 20:
        return None, None
    lat0 = math.radians(float(track.lat_deg[a]))
    x = np.radians(track.lon_deg[a : b + 1]) * math.cos(lat0) * EARTH_RADIUS_M
    y = np.radians(track.lat_deg[a : b + 1]) * EARTH_RADIUS_M
    t = track.t_s[a : b + 1]
    vx, vy = np.gradient(x, t), np.gradient(y, t)
    matrix = np.column_stack((2 * vx, 2 * vy, np.ones_like(vx)))
    rhs = vx**2 + vy**2
    try:
        (cx, cy, c), *_ = np.linalg.lstsq(matrix, rhs, rcond=None)
    except np.linalg.LinAlgError:
        return None, None
    radius_sq = c + cx**2 + cy**2
    if radius_sq <= 0:
        return None, None
    radius = math.sqrt(radius_sq)
    residual = float(np.sqrt(np.mean((np.hypot(vx - cx, vy - cy) - radius) ** 2)))
    if not (WIND_MIN_AIRSPEED_MPS <= radius <= WIND_MAX_AIRSPEED_MPS):
        return None, None
    if residual > WIND_MAX_RESIDUAL_MPS:
        return None, None
    toward = math.degrees(math.atan2(cx, cy)) % 360.0
    return (toward + 180.0) % 360.0, math.hypot(cx, cy) * 3.6


def _glide(track: Track, alt: FloatArray, a: int, b: int) -> Glide:
    t = track.t_s
    distance_m = float(np.sum(step_distances_m(track.lat_deg[a : b + 1], track.lon_deg[a : b + 1])))
    loss = float(alt[a] - alt[b])
    seconds = float(t[b] - t[a])
    return Glide(
        start_s=float(t[a]),
        end_s=float(t[b]),
        start_lat_deg=float(track.lat_deg[a]),
        start_lon_deg=float(track.lon_deg[a]),
        end_lat_deg=float(track.lat_deg[b]),
        end_lon_deg=float(track.lon_deg[b]),
        alt_start_m=float(alt[a]),
        alt_end_m=float(alt[b]),
        distance_km=distance_m / 1000.0,
        glide_ratio=distance_m / loss if loss >= MIN_GLIDE_LOSS_M else None,
        speed_kmh=distance_m / seconds * 3.6 if seconds > 0 else 0.0,
    )
