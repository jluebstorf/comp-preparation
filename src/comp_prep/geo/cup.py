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

from comp_prep.task.model import (
    CYLINDER,
    FINISH,
    LINE,
    SECTOR,
    START,
    TURN,
    Task,
    TaskFileError,
    TaskPoint,
    Zone,
    check_task,
)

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


# --- Tasks (spec 006, AC1) ----------------------------------------------------------------------
# A SeeYou task section, after the line "-----Related Tasks-----":
#   "Task name","Takeoff","Start","TP1",...,"Finish","Landing"
#   Options,TaskTime=03:00:00,...
#   ObsZone=0,Style=2,R1=5000m,A1=180,Line=1      (0 = the start, 1 = the first turnpoint, ...)
#   Point=1,"Name","Code",IT,4225.782N,01250.934E,...   (optional: the point itself)
# The takeoff and landing are not part of the task. Only turnpoint positions are read here:
# nothing about landing fields (ADR-0008).

_ZONE_KEY = re.compile(r"^(\w+)=(.*)$")


def _zone_length_m(text: str) -> float:
    text = text.strip()
    if text.lower().endswith("km"):
        return float(text[:-2]) * 1000.0
    value = parse_length_m(text)
    if value is None:
        raise ValueError("empty length")
    return value


def _zone_from_options(options: dict[str, str], name: str) -> Zone:
    try:
        radius = _zone_length_m(options.get("r1", "500m"))
        angle = float(options.get("a1", "180"))
    except ValueError:
        raise TaskFileError(
            f"the observation zone of {name} cannot be read ({options}); only lines, "
            "cylinders and sectors are understood"
        ) from None
    if options.get("line", "0").strip() == "1":
        return Zone(LINE, radius)
    if angle >= 180.0 and "r2" not in options:
        return Zone(CYLINDER, radius)
    return Zone(SECTOR, radius)


def _key_values(row: list[str]) -> dict[str, str]:
    out = {}
    for cell in row:
        match = _ZONE_KEY.match(cell.strip())
        if match:
            out[match.group(1).lower()] = match.group(2).strip()
    return out


def _task_time_s(text: str) -> float | None:
    parts = text.strip().split(":")
    if not text.strip():
        return None
    try:
        numbers = [int(p) for p in parts]
    except ValueError:
        raise TaskFileError(f"task time '{text}' is not in the form hh:mm:ss") from None
    seconds = 0
    for n in numbers:
        seconds = seconds * 60 + n
    if len(numbers) == 2:
        seconds *= 60  # hh:mm
    return float(seconds) if seconds > 0 else None


def _index(text: str, cell: str) -> int:
    if not text.strip().isdigit():
        raise TaskFileError(f"'{cell}' in the task section has no point number")
    return int(text)


_POINT_COLUMNS = ("name", "code", "country", "lat", "lon", "elev", "style")


def parse_cup_task(text: str) -> Task:
    """The one task in a SeeYou .cup file; ``TaskFileError`` names any problem."""
    try:
        records = _records(text)
    except CupError as error:
        raise TaskFileError(str(error)) from None
    marker = next(
        (i for i, (_, _, row) in enumerate(records) if row and row[0].strip().lower()
         == _TASKS_MARKER),
        None,
    )  # fmt: skip
    if marker is None:
        raise TaskFileError("the file has no task section ('-----Related Tasks-----')")
    try:
        waypoints = {w.name: w for w in parse_cup(text).waypoints}
    except CupError:
        waypoints = {}
    task_rows: list[list[str]] = []
    zones: dict[int, dict[str, str]] = {}
    points: dict[int, list[str]] = {}
    options: dict[str, str] = {}
    for _, _, row in records[marker + 1 :]:
        if not row or all(not c.strip() for c in row):
            continue
        first = row[0].strip()
        if first.lower().startswith("obszone="):
            values = _key_values(row)
            zones[_index(values["obszone"], first)] = values
        elif first.lower().startswith("point="):
            points[_index(first.split("=", 1)[1], first)] = row[1:]
        elif first.lower() == "options":
            options = _key_values(row[1:])
        elif first.lower().startswith(("starts=", "stl=")):
            continue  # alternative starts / start time: not needed for the route
        else:
            task_rows.append(row)
    if not task_rows:
        raise TaskFileError("the task section is empty: no task in the file")
    if len(task_rows) > 1:
        listed = ", ".join(r[0] for r in task_rows)
        raise TaskFileError(f"the file holds {len(task_rows)} tasks ({listed}); save only the "
                            "day's task in it")  # fmt: skip
    row = task_rows[0]
    names = [c.strip() for c in row[1:]]
    if len(names) < 5:
        raise TaskFileError(
            f"task '{row[0]}' lists {len(names)} point(s); expected takeoff, start, at least "
            "one turnpoint, finish and landing"
        )
    task_names = names[1:-1]  # without takeoff and landing
    task_points = []
    warnings = []
    for i, name in enumerate(task_names):
        role = START if i == 0 else FINISH if i == len(task_names) - 1 else TURN
        if i in points:
            try:
                cells = [name, *points[i][1:]][: len(_POINT_COLUMNS)]
                wp = _waypoint(0, cells, {c: n for n, c in enumerate(_POINT_COLUMNS)})
                lat, lon = wp.lat_deg, wp.lon_deg
            except ValueError as error:
                raise TaskFileError(f"the position of {name} cannot be read: {error}") from None
        elif name in waypoints:
            lat, lon = waypoints[name].lat_deg, waypoints[name].lon_deg
        else:
            raise TaskFileError(f"turnpoint '{name}' is in the task but not in the file")
        zone = _zone_from_options(zones.get(i, {}), name)
        if i not in zones:
            warnings.append(f"{name}: no observation zone in the file, assumed {zone.text()}")
        task_points.append(TaskPoint(role, name, lat, lon, zone))
    task_time = _task_time_s(options.get("tasktime", ""))
    aat = task_time is not None or any(z.get("aat", "0") == "1" for z in zones.values())
    return check_task(Task(row[0].strip(), tuple(task_points), aat, task_time, tuple(warnings)))


def read_cup_task(path: Path) -> Task:
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise TaskFileError(f"{path.name} is {size} bytes; a task file is much smaller")
    return parse_cup_task(path.read_bytes().decode("utf-8-sig", errors="replace"))


def turnpoint_names(path: Path) -> set[str]:
    """Names of all points in the organisers' waypoint file (to check a task's turnpoints;
    nothing about landing fields, ADR-0008)."""
    return {w.name for w in read_cup(path).waypoints}
