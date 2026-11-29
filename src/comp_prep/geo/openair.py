"""Read an OpenAir airspace file (the organisers' competition airspace).

Supported records: ``AC`` class, ``AN`` name, ``AL``/``AH`` floor/ceiling, ``DP`` point,
``V X=`` centre, ``V D=`` arc direction, ``DA`` arc by angles, ``DB`` arc between points and
``DC`` circle. Arcs and circles become points every 2 degrees. A zone that cannot be read is listed
with its line number and reason, never silently dropped. Heights are kept exactly as written and
parsed into value, unit and reference; a height without a reference (e.g. ``4000m``) is marked
"unstated" rather than assumed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from comp_prep.geo.geometry import bearing_deg, destination, distance_m

MAX_FILE_BYTES = 5_000_000
NAUTICAL_MILE_M = 1852.0
ARC_STEP_DEG = 2.0
_COORD = re.compile(
    r"(\d{1,3}):(\d{1,2})(?::(\d{1,2}(?:\.\d+)?)|(\.\d+))?\s*([NS])\s*[,\s]\s*"
    r"(\d{1,3}):(\d{1,2})(?::(\d{1,2}(?:\.\d+)?)|(\.\d+))?\s*([EW])",
    re.IGNORECASE,
)
_LEVEL = re.compile(
    r"^(?:(FL)\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(m|ft|f)?\s*(AMSL|MSL|AGL|AGND|GND|SFC)?)$",
    re.IGNORECASE,
)


class OpenAirError(ValueError):
    """The file as a whole cannot be read."""


@dataclass(frozen=True)
class Level:
    raw: str
    value: float | None  # None for SFC/GND
    unit: str  # "m", "ft", "FL" or "" for SFC
    reference: str  # "SFC", "AMSL", "AGL", "FL" or "unstated"


@dataclass
class Zone:
    line: int
    name: str = ""
    airspace_class: str = ""
    floor: Level | None = None
    ceiling: Level | None = None
    points: list[tuple[float, float]] = field(default_factory=list)


@dataclass(frozen=True)
class AirspaceFile:
    zones: list[Zone]
    problems: list[tuple[int, str]]  # (line number of the zone or record, reason)


def parse_level(text: str) -> Level:
    raw = text.strip()
    upper = raw.upper()
    if upper in {"SFC", "GND", "0", "0M", "0 M"}:
        return Level(raw, None, "", "SFC")
    match = _LEVEL.match(raw)
    if not match:
        raise ValueError(f"height '{raw}' is not understood")
    if match.group(1):
        return Level(raw, float(match.group(2)), "FL", "FL")
    unit = (match.group(4) or "").lower()
    unit = "ft" if unit in {"ft", "f"} else unit
    if not unit:
        raise ValueError(f"height '{raw}' has no unit (m or ft)")
    reference = (match.group(5) or "").upper()
    reference = {"MSL": "AMSL", "AGND": "AGL", "GND": "AGL", "SFC": "AGL"}.get(reference, reference)
    return Level(raw, float(match.group(3)), unit, reference or "unstated")


def parse_coordinates(text: str) -> tuple[float, float]:
    match = _COORD.search(text)
    if not match:
        raise ValueError(f"'{text.strip()}' is not a coordinate like 42:48:31 N 012:12:35 E")
    g = match.groups()
    lat = _dms(g[0], g[1], g[2], g[3], "lat")
    lon = _dms(g[5], g[6], g[7], g[8], "lon")
    return (-lat if g[4].upper() == "S" else lat, -lon if g[9].upper() == "W" else lon)


def _dms(deg: str, minutes: str, seconds: str | None, frac: str | None, axis: str) -> float:
    m = float(minutes) + (float(frac) if frac else 0.0)
    s = float(seconds) if seconds else 0.0
    if m >= 60 or s >= 60:
        raise ValueError(f"minutes or seconds out of range in {deg}:{minutes}")
    value = int(deg) + m / 60 + s / 3600
    if value > (90 if axis == "lat" else 180):
        raise ValueError(f"{axis} {value:.4f} is out of range")
    return value


def read_openair(path: Path) -> AirspaceFile:
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise OpenAirError(f"{path.name} is {size} bytes; more than {MAX_FILE_BYTES} is unexpected")
    return parse_openair(path.read_bytes().decode("utf-8-sig", errors="replace"))


@dataclass
class _State:
    centre: tuple[float, float] | None = None
    clockwise: bool = True
    error: str | None = None


def parse_openair(text: str) -> AirspaceFile:
    zones: list[Zone] = []
    problems: list[tuple[int, str]] = []
    zone: Zone | None = None
    state = _State()

    def finish() -> None:
        if zone is None:
            return
        reason = state.error or _incomplete(zone)
        if reason:
            problems.append((zone.line, f"zone '{zone.name or '?'}': {reason}"))
        else:
            zones.append(zone)

    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.split("*", 1)[0].strip()
        if not line:
            continue
        keyword, _, rest = line.partition(" ")
        keyword, rest = keyword.upper(), rest.strip()
        if keyword == "AC":
            finish()
            zone, state = Zone(line=number, airspace_class=rest), _State()
            continue
        if zone is None:
            problems.append((number, f"'{keyword}' before the first AC record"))
            continue
        if state.error:
            continue
        try:
            _apply(zone, state, keyword, rest)
        except ValueError as error:
            state.error = f"line {number}: {error}"
    finish()
    if not zones and not problems:
        raise OpenAirError("no airspace zone (AC record) found")
    return AirspaceFile(zones, problems)


def _incomplete(zone: Zone) -> str | None:
    if not zone.name:
        return "no name (AN)"
    if zone.floor is None or zone.ceiling is None:
        return "floor (AL) or ceiling (AH) missing"
    if len(zone.points) < 3:
        return "outline has fewer than 3 points"
    return None


def _apply(zone: Zone, state: _State, keyword: str, rest: str) -> None:
    if keyword == "AN":
        zone.name = rest
    elif keyword == "AL":
        zone.floor = parse_level(rest)
    elif keyword == "AH":
        zone.ceiling = parse_level(rest)
    elif keyword == "DP":
        zone.points.append(parse_coordinates(rest))
    elif keyword == "V":
        name, _, value = rest.partition("=")
        name, value = name.strip().upper(), value.strip()
        if name == "X":
            state.centre = parse_coordinates(value)
        elif name == "D":
            if value not in {"+", "-"}:
                raise ValueError(f"arc direction '{value}' is not + or -")
            state.clockwise = value == "+"
        else:
            raise ValueError(f"variable '{name}' is not supported")
    elif keyword == "DC":
        centre = _centre(state)
        radius_m = _number(rest, "circle radius") * NAUTICAL_MILE_M
        steps = int(360 / ARC_STEP_DEG)
        zone.points += [destination(*centre, i * ARC_STEP_DEG, radius_m) for i in range(steps)]
    elif keyword == "DA":
        parts = [p.strip() for p in rest.split(",")]
        if len(parts) != 3:
            raise ValueError("DA needs radius, start angle, end angle")
        radius_m = _number(parts[0], "arc radius") * NAUTICAL_MILE_M
        start, end = _number(parts[1], "start angle"), _number(parts[2], "end angle")
        zone.points += _arc(_centre(state), radius_m, start, end, state.clockwise)
    elif keyword == "DB":
        first, sep, second = rest.partition(",")
        # A coordinate itself may contain a comma between lat and lon; split on the E/W letter.
        match = re.match(r"(.+?[EW])\s*,\s*(.+)$", rest, re.IGNORECASE)
        if not match and not sep:
            raise ValueError("DB needs two coordinates")
        a = parse_coordinates(match.group(1) if match else first)
        b = parse_coordinates(match.group(2) if match else second)
        centre = _centre(state)
        radius_m = distance_m(*centre, *a)
        if abs(distance_m(*centre, *b) - radius_m) > max(200.0, 0.02 * radius_m):
            raise ValueError("DB end point is not on the same circle as its start point")
        start, end = bearing_deg(*centre, *a), bearing_deg(*centre, *b)
        zone.points += [a, *_arc(centre, radius_m, start, end, state.clockwise)[1:-1], b]
    else:
        raise ValueError(f"record '{keyword}' is not supported")


def _centre(state: _State) -> tuple[float, float]:
    if state.centre is None:
        raise ValueError("arc or circle without a centre (V X=)")
    return state.centre


def _number(text: str, what: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise ValueError(f"{what} '{text}' is not a number") from None
    if value < 0:
        raise ValueError(f"{what} '{text}' is negative")
    return value


def _arc(
    centre: tuple[float, float], radius_m: float, start: float, end: float, clockwise: bool
) -> list[tuple[float, float]]:
    sweep = (end - start) % 360 if clockwise else (start - end) % 360
    steps = max(1, int(sweep / ARC_STEP_DEG))
    sign = 1 if clockwise else -1
    angles = [start + sign * sweep * i / steps for i in range(steps + 1)]
    return [destination(*centre, a % 360, radius_m) for a in angles]
