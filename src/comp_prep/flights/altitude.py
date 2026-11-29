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


@dataclass(frozen=True)
class Altitude:
    """``alt_m_msl``: what the pilot's instrument shows (pressure + QNH). ``alt_gps_m_msl``:
    geometric height from GPS (geoid-corrected), the one to compare with terrain later."""

    alt_m_msl: FloatArray
    alt_gps_m_msl: FloatArray
    source: str  # "pressure+QNH", "pressure (no QNH)", "GPS (no pressure)"
    uncertain: bool
    reasons: tuple[str, ...]


def pressure_to_qnh_altitude(alt_pressure_m: FloatArray, qnh_hpa: float) -> FloatArray:
    """ISA pressure altitude -> altitude above MSL for the given QNH."""
    pressure = ISA_P0_HPA * (1 - alt_pressure_m / ISA_H_SCALE_M) ** ISA_EXPONENT
    result: FloatArray = ISA_H_SCALE_M * (1 - (pressure / qnh_hpa) ** (1 / ISA_EXPONENT))
    return result


def _gps_above_geoid(track: Track, qnh_hpa: float | None) -> FloatArray:
    """Some loggers (e.g. Oudie) do not say whether GPS altitude is above the ellipsoid or the
    geoid, and some that say "ellipsoid" are wrong. Choose the datum that makes GPS agree with
    pressure altitude on the ground; this only affects the GPS column, never the QNH altitude."""
    raw = track.alt_gps_m
    pressure = track.alt_pressure_m[:GROUND_FIXES]
    if qnh_hpa is not None:
        pressure = pressure_to_qnh_altitude(pressure, qnh_hpa)
    ground_gps = raw[:GROUND_FIXES]
    both = np.isfinite(pressure) & np.isfinite(ground_gps)
    if not both.any():
        return raw - (GEOID_HEIGHT_RIETI_M if track.gps_altitude_is_ellipsoid else 0.0)
    offset = float(np.median(ground_gps[both] - pressure[both]))
    ellipsoid = abs(offset - GEOID_HEIGHT_RIETI_M) < abs(offset)
    result: FloatArray = raw - (GEOID_HEIGHT_RIETI_M if ellipsoid else 0.0)
    return result


def altitude_msl(track: Track, qnh_hpa: float | None) -> Altitude:
    reasons: list[str] = []
    gps = _gps_above_geoid(track, qnh_hpa)
    pressure_ok = np.isfinite(track.alt_pressure_m)
    if pressure_ok.mean() < 0.9:
        if np.isfinite(gps).mean() < 0.9:
            reasons.append("neither pressure nor GPS altitude is recorded for most of the flight")
        else:
            reasons.append("no pressure altitude recorded; GPS altitude used")
        return Altitude(gps, gps, "GPS (no pressure)", True, tuple(reasons))
    if qnh_hpa is None:
        alt = track.alt_pressure_m.copy()
        source = "pressure (no QNH)"
        reasons.append("no QNH known for this day (save the day's Task page)")
    else:
        alt = pressure_to_qnh_altitude(track.alt_pressure_m, qnh_hpa)
        source = "pressure+QNH"
    ground = slice(0, GROUND_FIXES)
    both = np.isfinite(alt[ground]) & np.isfinite(gps[ground])
    if not both.any():
        reasons.append("no GPS altitude on the ground to cross-check the pressure altitude")
    else:
        offset = float(np.median(alt[ground][both] - gps[ground][both]))
        if abs(offset) > GROUND_DISAGREE_M:
            reasons.append(
                f"on the ground pressure and GPS altitude differ by {offset:+.0f} m (wrong QNH or "
                "faulty sensor?)"
            )
    return Altitude(alt, gps, source, bool(reasons), tuple(reasons))
