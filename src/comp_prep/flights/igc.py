"""Read the fixes (B records) of an IGC flight log into arrays.

Only time, position, altitudes and the engine sensors are read. The pilot-name header line is
never stored. A file that cannot be read raises ``IgcError`` with a plain reason.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np
import numpy.typing as npt

FloatArray = npt.NDArray[np.float64]

_I_RECORD = re.compile(r"^I(\d{2})((?:\d{4}[A-Z0-9]{3})*)")
_DATE = re.compile(r"^HFDTE(?:DATE:)?(\d{2})(\d{2})(\d{2})")
MAX_BAD_FIX_SHARE = 0.05
MIN_FIXES = 60


class IgcError(ValueError):
    """The flight log cannot be used. The message says why."""


@dataclass(frozen=True)
class Track:
    """Fixes in time order. ``t_s`` is seconds after midnight UTC of the flight date (may pass
    86 400 if the flight crosses midnight). Missing values are NaN."""

    flight_date: date | None
    t_s: FloatArray
    lat_deg: FloatArray
    lon_deg: FloatArray
    alt_pressure_m: FloatArray
    alt_gps_m: FloatArray
    enl: FloatArray | None
    mop: FloatArray | None
    gps_altitude_is_ellipsoid: bool
    bad_fixes: int
    gps_datum_declared: bool = False  # True if the header has an HFALG line


def _extensions(line: str) -> dict[str, tuple[int, int]]:
    """'I033638FXA3940SIU4143ENL' -> {'FXA': (35, 38), ...} as 0-based slice bounds."""
    match = _I_RECORD.match(line)
    if match is None:
        return {}
    found: dict[str, tuple[int, int]] = {}
    body = match.group(2)
    for index in range(0, len(body), 7):
        start, end, code = (
            int(body[index : index + 2]),
            int(body[index + 2 : index + 4]),
            body[index + 4 : index + 7],
        )
        found[code] = (start - 1, end)
    return found


def _coordinate(text: str, degree_digits: int) -> float:
    degrees = int(text[:degree_digits])
    minutes = int(text[degree_digits : degree_digits + 5]) / 1000.0
    value = degrees + minutes / 60.0
    return -value if text[-1] in "SW" else value


def read_track(path: Path) -> Track:
    try:
        text = path.read_text(encoding="latin-1")
    except OSError as error:
        raise IgcError(f"cannot open the file ({error.strerror})") from error
    if not text.startswith("A"):
        raise IgcError("does not start with an IGC 'A' record, so it is not an IGC file")
    extensions: dict[str, tuple[int, int]] = {}
    flight_date: date | None = None
    ellipsoid = False
    declared = False
    rows: list[tuple[float, float, float, float, float, float, float]] = []
    bad = 0
    for line in text.splitlines():
        if line.startswith("B"):
            row = _parse_fix(line, extensions)
            if row is None:
                bad += 1
            else:
                rows.append(row)
        elif line.startswith("I") and not extensions:
            extensions = _extensions(line)
        elif match := _DATE.match(line):
            day, month, year = (int(g) for g in match.groups())
            try:
                flight_date = date(2000 + year, month, day)
            except ValueError as error:
                raise IgcError("the flight date in the header is invalid") from error
        elif line.startswith("HFALG"):
            ellipsoid = "ELL" in line.upper()
            declared = True
    if len(rows) < MIN_FIXES:
        raise IgcError(f"only {len(rows)} usable position fixes; too few for a flight")
    if bad > MAX_BAD_FIX_SHARE * (len(rows) + bad):
        raise IgcError(f"{bad} of {len(rows) + bad} position fixes are unreadable")
    data = np.array(rows, dtype=np.float64)
    t = _unwrap_midnight(data[:, 0])
    # Drop repeated or backwards times: keep a fix only if it is later than every fix before it.
    previous_max = np.concatenate(([-np.inf], np.maximum.accumulate(t)[:-1]))
    order_ok = t > previous_max
    data, t = data[order_ok], t[order_ok]
    return Track(
        flight_date=flight_date,
        t_s=t,
        lat_deg=data[:, 1],
        lon_deg=data[:, 2],
        alt_pressure_m=data[:, 3],
        alt_gps_m=data[:, 4],
        enl=data[:, 5] if "ENL" in extensions else None,
        mop=data[:, 6] if "MOP" in extensions else None,
        gps_altitude_is_ellipsoid=ellipsoid,
        bad_fixes=bad,
        gps_datum_declared=declared,
    )


def _sensor(line: str, bounds: tuple[int, int] | None) -> float:
    if bounds is None or len(line) < bounds[1]:
        return float("nan")
    raw = line[bounds[0] : bounds[1]]
    return float(raw) if raw.isascii() and raw.isdigit() else float("nan")


def _parse_fix(
    line: str, extensions: dict[str, tuple[int, int]]
) -> tuple[float, float, float, float, float, float, float] | None:
    if len(line) < 35 or line[24] not in "AV":
        return None
    try:
        hours, minutes, seconds = int(line[1:3]), int(line[3:5]), int(line[5:7])
        lat = _coordinate(line[7:15], 2)
        lon = _coordinate(line[15:24], 3)
        pressure = float(int(line[25:30]))
        gps = float(int(line[30:35]))
    except ValueError:
        return None
    if not (abs(lat) <= 90 and abs(lon) <= 180) or (lat == 0 and lon == 0):
        return None
    if line[24] == "V":
        gps = float("nan")  # 2D or no GPS fix: GPS altitude not trustworthy
    if pressure == 0:
        pressure = float("nan")  # logger without (working) pressure sensor
    return (
        hours * 3600.0 + minutes * 60.0 + seconds,
        lat,
        lon,
        pressure,
        gps,
        _sensor(line, extensions.get("ENL")),
        _sensor(line, extensions.get("MOP")),
    )


def _unwrap_midnight(t: FloatArray) -> FloatArray:
    jumps = np.concatenate(([0.0], np.where(np.diff(t) < -43_200, 86_400.0, 0.0)))
    result: FloatArray = t + np.cumsum(jumps)
    return result
