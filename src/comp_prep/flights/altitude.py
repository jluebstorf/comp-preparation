"""Altitude above sea level from pressure altitude and the day's QNH, with a GPS cross-check.

Pressure altitude in IGC files is ISA altitude referenced to 1013.25 hPa. With the day's QNH it
becomes height above mean sea level. GPS altitude is only a cross-check: loggers that record it
above the WGS84 ellipsoid are corrected with the geoid height around Rieti.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from comp_prep.flights.igc import FloatArray, Track

ISA_P0_HPA = 1013.25
ISA_H_SCALE_M = 44_330.77
ISA_EXPONENT = 5.255_88
# EGM96 geoid height in central Italy (Rieti ~42.4 N 12.9 E) is about 47-49 m. Used only for the
# GPS cross-check, never for a height that is reported.
GEOID_HEIGHT_RIETI_M = 48.0
# On the ground both altitudes must agree; in flight they legitimately differ: in warm air a
# pressure altimeter reads low (about 4 % per 10 degC above standard, i.e. 150-200 m at 2 500 m on
# a hot Rieti afternoon - seen in the PO's real flights). So the check is done on the ground.
GROUND_DISAGREE_M = 50.0
GROUND_FIXES = 20
# Note for a log that does not state its GPS datum and has no ground comparison to choose one:
# its GPS heights may be ~48 m off, so they are not used for observed heights (ADR-0011).
DATUM_UNKNOWN_NOTE = "GPS datum not stated by the logger; assumed geoid"


@dataclass(frozen=True)
class Altitude:
    """``alt_m_msl``: what the pilot's instrument shows (pressure + QNH). ``alt_gps_m_msl``:
    geometric height from GPS (geoid-corrected), the one to compare with terrain later."""

    alt_m_msl: FloatArray
    alt_gps_m_msl: FloatArray
    source: str  # "pressure+QNH", "pressure (no QNH)", "GPS (no pressure)"
    uncertain: bool
    reasons: tuple[str, ...]
    notes: tuple[str, ...] = ()  # harmless remarks, e.g. a guessed GPS datum


def pressure_to_qnh_altitude(alt_pressure_m: FloatArray, qnh_hpa: float) -> FloatArray:
    """ISA pressure altitude -> altitude above MSL for the given QNH."""
    pressure = ISA_P0_HPA * (1 - alt_pressure_m / ISA_H_SCALE_M) ** ISA_EXPONENT
    result: FloatArray = ISA_H_SCALE_M * (1 - (pressure / qnh_hpa) ** (1 / ISA_EXPONENT))
    return result


MAX_FILLED_GAP_S = 30.0


def fill_short_gaps(t: FloatArray, values: FloatArray) -> tuple[FloatArray, float]:
    """Interpolate gaps of missing altitude up to MAX_FILLED_GAP_S; longer gaps stay missing.
    Returns the filled series and the longest gap (s) left unfilled."""
    missing = ~np.isfinite(values)
    if not missing.any() or missing.all():
        return values, (float(t[-1] - t[0]) if missing.all() else 0.0)
    filled = values.copy()
    good = ~missing
    filled[missing] = np.interp(t[missing], t[good], values[good])
    longest = 0.0
    padded = np.concatenate(([False], missing, [False]))
    edges = np.flatnonzero(np.diff(padded.astype(np.int8)))
    for a, b in zip(edges[::2], edges[1::2], strict=True):
        before = t[a - 1] if a > 0 else t[a]
        after = t[b] if b < len(t) else t[b - 1]
        gap = float(after - before)
        if gap > MAX_FILLED_GAP_S:
            filled[a:b] = np.nan
            longest = max(longest, gap)
    return filled, longest


def _gps_above_geoid(
    track: Track, qnh_hpa: float | None, ground: slice
) -> tuple[FloatArray, str | None]:
    """GPS height above the geoid. If the logger states its datum (HFALG line) that is used.
    Only loggers that do not state it (e.g. Oudie) get the datum chosen from the ground
    comparison, and that choice is reported as a note."""
    raw = track.alt_gps_m
    if track.gps_datum_declared:
        result: FloatArray = raw - (
            GEOID_HEIGHT_RIETI_M if track.gps_altitude_is_ellipsoid else 0.0
        )
        return result, None
    pressure = track.alt_pressure_m[ground]
    if qnh_hpa is not None:
        pressure = pressure_to_qnh_altitude(pressure, qnh_hpa)
    ground_gps = raw[ground]
    both = np.isfinite(pressure) & np.isfinite(ground_gps)
    if not both.any():
        return raw.copy(), DATUM_UNKNOWN_NOTE
    offset = float(np.median(ground_gps[both] - pressure[both]))
    ellipsoid = abs(offset - GEOID_HEIGHT_RIETI_M) < abs(offset)
    guessed: FloatArray = raw - (GEOID_HEIGHT_RIETI_M if ellipsoid else 0.0)
    datum = "ellipsoid" if ellipsoid else "geoid"
    return guessed, f"GPS datum not stated by the logger; {datum} assumed from the ground check"


def altitude_msl(track: Track, qnh_hpa: float | None, takeoff_index: int | None = None) -> Altitude:
    """``takeoff_index``: fixes before it are on the ground and used for the cross-check. If the
    log starts (almost) at takeoff there is no ground check, and that is a reason."""
    reasons: list[str] = []
    notes: list[str] = []
    if takeoff_index is None:
        ground = slice(0, GROUND_FIXES)
    else:
        ground = slice(max(0, takeoff_index - GROUND_FIXES), takeoff_index)
    gps, datum_note = _gps_above_geoid(track, qnh_hpa, ground)
    if datum_note:
        notes.append(datum_note)
    gps, _ = fill_short_gaps(track.t_s, gps)
    pressure_ok = np.isfinite(track.alt_pressure_m)
    if pressure_ok.mean() < 0.9:
        if np.isfinite(gps).mean() < 0.9:
            reasons.append("neither pressure nor GPS altitude is recorded for most of the flight")
        else:
            reasons.append("no pressure altitude recorded; GPS altitude used")
        return Altitude(gps, gps, "GPS (no pressure)", True, tuple(reasons), tuple(notes))
    if qnh_hpa is None:
        alt = track.alt_pressure_m.copy()
        source = "pressure (no QNH)"
        reasons.append("no QNH known for this day (save the day's Task page)")
    else:
        alt = pressure_to_qnh_altitude(track.alt_pressure_m, qnh_hpa)
        source = "pressure+QNH"
    alt, longest_gap = fill_short_gaps(track.t_s, alt)
    if longest_gap > 0:
        reasons.append(f"altitude missing for {longest_gap:.0f} s in one stretch")
    elif not np.isfinite(alt).all():
        reasons.append("altitude missing in parts of the log")
    if ground.stop - ground.start < 5:
        reasons.append("the log starts at takeoff, so the altitude cannot be checked on the ground")
    both = np.isfinite(alt[ground]) & np.isfinite(gps[ground])
    if not both.any():
        reasons.append("no GPS altitude on the ground to cross-check the pressure altitude")
    else:
        offset = float(np.median(alt[ground][both] - gps[ground][both]))
        if abs(offset) > GROUND_DISAGREE_M:
            reasons.append(
                f"on the ground pressure and GPS altitude differ by {offset:+.0f} m "
                "(wrong QNH, faulty sensor or GPS not yet settled?)"
            )
    return Altitude(alt, gps, source, bool(reasons), tuple(reasons), tuple(notes))
