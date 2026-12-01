"""Read a SeeYou waypoint file (.cup): turnpoints and landable fields.

Columns are found by the header names, so both the old (``rwlen,freq,desc``) and the newer
(``rwwidth``, ``userdata``, ``pics``) layouts work. A line that cannot be read is reported with its
line number and reason; nothing is guessed. A ``.cupx`` (SeeYou's zip of pictures plus
``POINTS.CUP``) is read through its ``POINTS.CUP``.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import Path

MAX_FILE_BYTES = 5_000_000
FEET_M = 0.3048
NAUTICAL_MILE_M = 1852.0
STATUTE_MILE_M = 1609.344

# SeeYou "style" codes. Landable = 2, 3, 4, 5.
STYLE_KIND = {
    2: "airfield (grass)",
    3: "outlanding field",
    4: "gliding site",
    5: "airfield (paved)",
}
LANDABLE_STYLES = frozenset(STYLE_KIND)
_REQUIRED = ("name", "code", "lat", "lon", "elev", "style")
_TASKS_MARKER = "-----related tasks-----"
_COORD = re.compile(r"^(\d{2,3})(\d{2}\.\d+)([NSEW])$")
_LENGTH = re.compile(r"^(\d+(?:\.\d+)?)\s*(m|ft|nm|ml)?$", re.IGNORECASE)
_PHONE = re.compile(r"\+?\d[\d -]{6,}\d")
ORGANISERS = "organisers"


class CupError(ValueError):
    """The file as a whole cannot be read."""


@dataclass(frozen=True)
class Waypoint:
    line: int
    name: str
    code: str
    lat_deg: float
    lon_deg: float
    elevation_m: float | None
    style: int
    runway_dir_deg: int | None
    runway_length_m: float | None
    frequency: str
    description: str
    source: str = ORGANISERS  # "organisers" or "streckenflug.at" (ADR-0010)

    @property
    def landable(self) -> bool:
        return self.style in LANDABLE_STYLES

    @property
    def kind(self) -> str:
        return STYLE_KIND.get(self.style, "turnpoint")

    @property
    def phones(self) -> list[str]:
        """Phone numbers written in the description (at least 8 digits)."""
        found = [m.group(0).strip() for m in _PHONE.finditer(self.description)]
        return [p for p in found if sum(ch.isdigit() for ch in p) >= 8]


@dataclass(frozen=True)
class CupFile:
    waypoints: list[Waypoint]
    problems: list[tuple[int, str]]  # (line number, reason)


def parse_coordinate(text: str, axis: str) -> float:
    """``4225.782N`` / ``01250.934E`` → decimal degrees (south and west negative)."""
    match = _COORD.match(text.strip())
    hemispheres = "NS" if axis == "lat" else "EW"
    if not match or match.group(3) not in hemispheres:
        raise ValueError(f"{axis} '{text}' is not in the form DDMM.mmmN / DDDMM.mmmE")
    degrees, minutes = int(match.group(1)), float(match.group(2))
    limit = 90 if axis == "lat" else 180
    if (axis == "lat" and len(match.group(1)) != 2) or (axis == "lon" and len(match.group(1)) != 3):
        raise ValueError(f"{axis} '{text}' has the wrong number of degree digits")
    if minutes >= 60 or degrees + minutes / 60 > limit:
        raise ValueError(f"{axis} '{text}' is out of range")
    value = degrees + minutes / 60
    return -value if match.group(3) in "SW" else value


def parse_length_m(text: str, default_unit: str = "m") -> float | None:
    """``391.0m`` / ``1200ft`` / ``0.3nm`` → metres; empty → None."""
    text = text.strip()
    if not text:
        return None
    match = _LENGTH.match(text)
    if not match:
        raise ValueError(f"'{text}' is not a length (expected e.g. 391.0m or 1200ft)")
    value = float(match.group(1))
    unit = (match.group(2) or default_unit).lower()
    factor = {"m": 1.0, "ft": FEET_M, "nm": NAUTICAL_MILE_M, "ml": STATUTE_MILE_M}[unit]
    return value * factor


def read_cup(path: Path) -> CupFile:
    if path.suffix.lower() == ".cupx":
        try:
            return parse_cup(_points_from_cupx(path).decode("utf-8-sig", errors="replace"))
        except CupError as error:
            raise CupError(f"{path.name}: {error}") from None
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise CupError(f"{path.name} is {size} bytes; more than {MAX_FILE_BYTES} is not expected")
    text = path.read_bytes().decode("utf-8-sig", errors="replace")
    return parse_cup(text)


def _points_from_cupx(path: Path) -> bytes:
    """The ``POINTS.CUP`` inside a .cupx (the pictures are not read)."""
    again = "download the catalogue again, or choose another file with --ratings"
    too_big = f"its POINTS.CUP is larger than {MAX_FILE_BYTES // 1_000_000} MB; {again}"
    try:
        with zipfile.ZipFile(path) as archive:
            members = [i for i in archive.infolist() if i.filename.upper() == "POINTS.CUP"]
            if len(members) != 1:
                found = "no" if not members else f"{len(members)}"
                raise CupError(f"has {found} POINTS.CUP inside (exactly one expected); {again}")
            if members[0].file_size > MAX_FILE_BYTES:
                raise CupError(too_big)
            with archive.open(members[0]) as member:
                data = member.read(MAX_FILE_BYTES + 1)
    except (zipfile.BadZipFile, zlib.error, EOFError) as error:
        raise CupError(f"is damaged and cannot be read ({error}); {again}") from None
    except (RuntimeError, NotImplementedError) as error:  # encrypted, unsupported compression
        raise CupError(f"cannot be opened ({error}); {again}") from None
    if len(data) > MAX_FILE_BYTES:
        raise CupError(too_big)
    return data


def _records(text: str) -> list[tuple[int, int, list[str]]]:
    """CSV records with the file lines they start and end on (a quote can span lines)."""
    reader = csv.reader(io.StringIO(text, newline=""))
    records = []
    start = 1
    try:
        for row in reader:
            records.append((start, reader.line_num, row))
            start = reader.line_num + 1
    except csv.Error as error:
        raise CupError(f"line {reader.line_num}: {error}") from None
    return records


def parse_cup(text: str) -> CupFile:
    records = _records(text)
    if not records:
        raise CupError("the waypoint file is empty")
    header = [h.strip().lower() for h in records[0][2]]
    missing = [col for col in _REQUIRED if col not in header]
    if missing:
        raise CupError(f"the header line has no column(s) {', '.join(missing)}")
    col = {name: header.index(name) for name in header}
    waypoints: list[Waypoint] = []
    problems: list[tuple[int, str]] = []
    for number, last, row in records[1:]:
        if not row or all(not cell.strip() for cell in row):
            continue
        if row[0].strip().lower() == _TASKS_MARKER:
            break
        if last > number:
            # One waypoint per line: an unclosed quote has swallowed the following line(s).
            problems.append(
                (number, f"unclosed quote joins lines {number}-{last}; none of them was read")
            )
            continue
        try:
            waypoints.append(_waypoint(number, row, col))
        except ValueError as error:
            problems.append((number, str(error)))
    return CupFile(waypoints, problems)


def _cell(row: list[str], col: dict[str, int], name: str) -> str:
    index = col.get(name)
    if index is None or index >= len(row):
        return ""
    return row[index].strip()


def _waypoint(number: int, row: list[str], col: dict[str, int]) -> Waypoint:
    if len(row) < len(_REQUIRED):
        raise ValueError("line has too few columns")
    if len(row) > len(col):
        raise ValueError(f"line has {len(row)} columns, the header has {len(col)}")
    name = _cell(row, col, "name")
    if not name:
        raise ValueError("no name")
    style_text = _cell(row, col, "style") or "0"
    if not style_text.isdigit():
        raise ValueError(f"style '{style_text}' is not a number")
    rwdir_text = _cell(row, col, "rwdir")
    if rwdir_text and not (rwdir_text.isdigit() and int(rwdir_text) <= 360):
        raise ValueError(f"runway direction '{rwdir_text}' is not 0-360")
    runway_length = parse_length_m(_cell(row, col, "rwlen"))
    return Waypoint(
        line=number,
        name=name,
        code=_cell(row, col, "code"),
        lat_deg=parse_coordinate(_cell(row, col, "lat"), "lat"),
        lon_deg=parse_coordinate(_cell(row, col, "lon"), "lon"),
        elevation_m=parse_length_m(_cell(row, col, "elev")),
        style=int(style_text),
        runway_dir_deg=int(rwdir_text) if rwdir_text else None,
        runway_length_m=runway_length if runway_length else None,
        frequency=_cell(row, col, "freq"),
        description=_cell(row, col, "desc"),
    )


# --- Task sections (spec 006, AC1) ------------------------------------------------------------
# Raw reading only: what the task section says and where its named points are. Turning that into a
# task (zones, roles) is ``comp_prep.task.cupfile``'s job. Nothing about landing fields (ADR-0008).


@dataclass(frozen=True)
class TaskSection:
    """The rows after "-----Related Tasks-----": task lines, ``ObsZone=``, ``Point=`` and
    ``Options`` rows (cells as written)."""

    task_rows: list[list[str]]
    zones: dict[int, dict[str, str]]  # point number (0 = start) -> lower-case key -> value
    points: dict[int, list[str]]  # point number -> cells after "Point=N"
    options: dict[str, str]  # lower-case key -> value


_KEY_VALUE = re.compile(r"^(\w+)=(.*)$")
_DIGITS = re.compile(r"^[0-9]+$")


def _key_values(row: list[str]) -> dict[str, str]:
    out = {}
    for cell in row:
        match = _KEY_VALUE.match(cell.strip())
        if match:
            out[match.group(1).lower()] = match.group(2).strip()
    return out


def _number(text: str, cell: str) -> int:
    if not _DIGITS.match(text.strip()):
        raise CupError(f"'{cell}' in the task section has no point number")
    return int(text)


def task_section(text: str) -> TaskSection | None:
    """The task section, or None if the file has none; ``CupError`` if it cannot be read."""
    records = _records(text)
    marker = next((i for i, (_, _, row) in enumerate(records)
                   if row and row[0].strip().lower() == _TASKS_MARKER), None)  # fmt: skip
    if marker is None:
        return None
    section = TaskSection([], {}, {}, {})
    for _, _, row in records[marker + 1 :]:
        if not row or all(not c.strip() for c in row):
            continue
        first = row[0].strip()
        lower = first.lower()
        if lower.startswith("obszone="):
            values = _key_values(row)
            section.zones[_number(values["obszone"], first)] = values
        elif lower.startswith("point="):
            section.points[_number(first.split("=", 1)[1], first)] = row[1:]
        elif lower == "options":
            section.options.update(_key_values(row[1:]))
        elif lower.startswith(("starts=", "stl=")):
            continue  # alternative starts / start time: not needed for the route
        else:
            section.task_rows.append(row)
    return section


_POINT_COLUMNS = ("name", "code", "country", "lat", "lon", "elev", "style")


def point_row_position(name: str, cells: list[str]) -> tuple[float, float]:
    """Position from the cells of a ``Point=N`` row (name, code, country, lat, lon, ...)."""
    row = [name, *cells[1:]][: len(_POINT_COLUMNS)]
    wp = _waypoint(0, row, {c: n for n, c in enumerate(_POINT_COLUMNS)})
    return wp.lat_deg, wp.lon_deg


@dataclass(frozen=True)
class NamedPositions:
    positions: dict[str, list[tuple[float, float]]]  # every position given for a name
    problem: str  # why the waypoint list (or some of its lines) could not be read, "" if fine


def named_positions(text: str) -> NamedPositions:
    """Positions of the named points above the task section (turnpoints only matter here)."""
    try:
        parsed = parse_cup(text)
    except CupError as error:
        return NamedPositions({}, str(error))
    positions: dict[str, list[tuple[float, float]]] = {}
    for w in parsed.waypoints:
        positions.setdefault(w.name, []).append((w.lat_deg, w.lon_deg))
    problem = "; ".join(f"line {n}: {why}" for n, why in parsed.problems[:3])
    return NamedPositions(positions, problem)


def turnpoint_names(path: Path) -> set[str]:
    """Names of all points in the organisers' waypoint file (to check a task's turnpoints;
    nothing about landing fields, ADR-0008)."""
    return {w.name for w in read_cup(path).waypoints}
