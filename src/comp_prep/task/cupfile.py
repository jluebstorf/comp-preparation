"""Read a SeeYou task (.cup with a task section) into a :class:`Task` (spec 006, AC1).

The file's rows come from ``geo.cup`` (the only module that reads .cup files, ADR-0008); here
they become start, turnpoints and finish with their zones. The takeoff and landing on the task
line are not part of the task. SeeYou files carry no minimum finish height: give it with
``comp-prep task --finish-min`` when the briefing sets one.
"""

from __future__ import annotations

import math
from pathlib import Path

from comp_prep.geo.cup import (
    MAX_FILE_BYTES,
    CupError,
    named_positions,
    parse_length_m,
    point_row_position,
    task_section,
)
from comp_prep.task.model import (
    CYLINDER,
    FINISH,
    LINE,
    SECTOR,
    START,
    SYMMETRIC,
    TO_NEXT,
    TO_PREVIOUS,
    TO_START,
    TURN,
    Task,
    TaskFileError,
    TaskPoint,
    Zone,
    check_task,
)

DEFAULT_RADIUS = "500m"
# SeeYou ObsZone Style: 1 symmetric, 2 to the next point, 3 to the previous, 4 to the start
CUP_STYLES = {"1": SYMMETRIC, "2": TO_NEXT, "3": TO_PREVIOUS, "4": TO_START}


def _zone_length_m(text: str) -> float:
    text = text.strip()
    if text.lower().endswith("km"):
        return float(text[:-2]) * 1000.0
    value = parse_length_m(text)
    if value is None:
        raise ValueError("empty length")
    return value


def zone_from_options(options: dict[str, str], name: str) -> Zone:
    try:
        radius = _zone_length_m(options.get("r1", DEFAULT_RADIUS))
        angle = float(options.get("a1", "180"))
    except ValueError:
        raise TaskFileError(
            f"the observation zone of {name} cannot be read ({options}); only lines, "
            "cylinders and sectors are understood"
        ) from None
    if options.get("line", "0").strip() == "1":
        return Zone(LINE, radius)
    try:  # SeeYou writes "R2=0m" when there is no second zone
        second = _zone_length_m(options["r2"]) > 0 if "r2" in options else False
    except ValueError:
        second = True  # unreadable: treated as a shape the AAT planner refuses
    if angle >= 180.0 and not second:
        return Zone(CYLINDER, radius)
    if second or not 0.0 < angle < 180.0:
        return Zone(SECTOR, radius)  # keyhole and other shapes: a racing task turns at the point
    style = options.get("style", "").strip()
    if style == "0":
        # Fixed direction. A12 points from the sector back to the point: the sector opens
        # towards A12 + 180 (XCSoar's SeeYou reader; confirmed on real Rieti 2025 logs, where
        # all 19 pilots turned in the half opposite to A12=210, i.e. around 30 deg).
        try:
            axis = (float(options["a12"]) + 180.0) % 360.0
        except (KeyError, ValueError):
            return Zone(SECTOR, radius)
        if not math.isfinite(axis):
            return Zone(SECTOR, radius)
        return Zone(SECTOR, radius, start_radial_deg=(axis - angle) % 360.0,
                    end_radial_deg=(axis + angle) % 360.0)  # fmt: skip
    orientation = CUP_STYLES.get(style, "")
    return Zone(SECTOR, radius, orientation=orientation, half_angle_deg=angle if orientation
                else None)  # fmt: skip


def task_time_s(text: str) -> float | None:
    if not text.strip():
        return None
    try:
        numbers = [int(p) for p in text.strip().split(":")]
    except ValueError:
        raise TaskFileError(f"task time '{text}' is not in the form hh:mm:ss") from None
    seconds = 0
    for n in numbers:
        seconds = seconds * 60 + n
    if len(numbers) == 2:
        seconds *= 60  # hh:mm
    return float(seconds) if seconds > 0 else None


def parse_cup_task(text: str) -> Task:
    """The one task in a SeeYou .cup file; ``TaskFileError`` names any problem."""
    try:
        section = task_section(text)
    except CupError as error:
        raise TaskFileError(str(error)) from None
    if section is None:
        raise TaskFileError("the file has no task section ('-----Related Tasks-----')")
    if not section.task_rows:
        raise TaskFileError("the task section is empty: no task in the file")
    if len(section.task_rows) > 1:
        listed = ", ".join(r[0] for r in section.task_rows)
        raise TaskFileError(f"the file holds {len(section.task_rows)} tasks ({listed}); save "
                            "only the day's task in it")  # fmt: skip
    row = section.task_rows[0]
    names = [c.strip() for c in row[1:]]
    if len(names) < 5:
        raise TaskFileError(
            f"task '{row[0]}' lists {len(names)} point(s); expected takeoff, start, at least "
            "one turnpoint, finish and landing"
        )
    task_names = names[1:-1]  # without takeoff and landing
    # A file may hold only the task section with Point= rows: then the waypoint list above it
    # is not needed, and why it could not be read is said only when a point is missing.
    named = named_positions(text)
    points = []
    warnings = []
    for i, name in enumerate(task_names):
        role = START if i == 0 else FINISH if i == len(task_names) - 1 else TURN
        if i in section.points:
            try:
                lat, lon = point_row_position(name, section.points[i])
            except ValueError as error:
                raise TaskFileError(f"the position of {name} cannot be read: {error}") from None
        else:
            found = named.positions.get(name, [])
            if not found:
                why = f" (the waypoint list: {named.problem})" if named.problem else ""
                raise TaskFileError(f"turnpoint '{name}' is in the task but not in the file{why}")
            if len(set(found)) > 1:
                raise TaskFileError(
                    f"turnpoint '{name}' appears {len(found)} times in the file at different "
                    "positions; keep only the right one"
                )
            lat, lon = found[0]
        zone_options = section.zones.get(i)
        zone = zone_from_options(zone_options or {}, name)
        if zone_options is None:
            warnings.append(f"{name}: no observation zone in the file, assumed {zone.text()}")
        elif "r1" not in zone_options:
            warnings.append(f"{name}: no zone radius in the file, assumed {zone.text()}")
        points.append(TaskPoint(role, name, lat, lon, zone))
    time_s = task_time_s(section.options.get("tasktime", ""))
    aat = time_s is not None or any(z.get("aat", "0") == "1" for z in section.zones.values())
    return check_task(Task(row[0].strip(), tuple(points), aat, time_s, tuple(warnings)))


def read_cup_task(path: Path) -> Task:
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise TaskFileError(f"{path.name} is {size} bytes; a task file is much smaller")
    return parse_cup_task(path.read_bytes().decode("utf-8-sig", errors="replace"))
