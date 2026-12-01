"""Read an XCSoar task file (.tsk, XML) (spec 006, AC1)."""

from __future__ import annotations

from pathlib import Path
from xml.etree.ElementTree import Element

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from comp_prep.task.cupfile import read_cup_task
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

MAX_FILE_BYTES = 1_000_000
AAT_TYPES = {"AAT", "MAT"}
ROLES = {"start": START, "turn": TURN, "area": TURN, "finish": FINISH}
UNSUPPORTED = {"optionalstart": "optional starts are not supported; save the task with one start"}


def _number(element: Element, key: str, what: str) -> float:
    text = element.get(key)
    try:
        return float(text) if text is not None else float("nan")
    except ValueError:
        raise TaskFileError(f"{what}: '{key}' is not a number ({text})") from None


def _zone(element: Element | None, name: str) -> Zone:
    if element is None:
        raise TaskFileError(f"{name} has no observation zone in the task file")
    kind = (element.get("type") or "").lower()
    if kind == "line":
        return Zone(LINE, _number(element, "length", name) / 2)
    if kind == "matcylinder" and not element.get("radius"):
        return Zone(CYLINDER, 1609.344)  # an MAT cylinder without a radius is one mile
    if kind in ("cylinder", "matcylinder"):
        return Zone(CYLINDER, _number(element, "radius", name))  # no radius: refused later
    radius = _number(element, "radius", name)
    if radius != radius:  # NaN: a shape without a radius
        raise TaskFileError(f"the observation zone of {name} ('{kind}') cannot be read")
    if kind in ("sector", "annularsector"):
        start = _number(element, "start_radial", name)
        end = _number(element, "end_radial", name)
        inner = _number(element, "inner_radius", name) if kind == "annularsector" else 0.0
        if start != start or end != end or inner != inner or not 0 <= inner < radius:
            raise TaskFileError(f"the sector of {name} has no readable sides or inner radius")
        return Zone(SECTOR, radius, inner_radius_m=inner, start_radial_deg=start % 360.0,
                    end_radial_deg=end % 360.0)  # fmt: skip
    return Zone(SECTOR, radius)


def parse_tsk(text: str) -> Task:
    try:
        root = ElementTree.fromstring(text)
    except (ElementTree.ParseError, DefusedXmlException) as error:
        raise TaskFileError(f"the task file is not readable XML ({error})") from None
    if root.tag != "Task":
        raise TaskFileError(f"the file holds '{root.tag}', not one XCSoar task")
    points = []
    for i, element in enumerate(root.findall("Point")):
        kind = (element.get("type") or "").lower()
        if kind in UNSUPPORTED:
            raise TaskFileError(f"point {i + 1} of the task: {UNSUPPORTED[kind]}")
        role = ROLES.get(kind)
        waypoint = element.find("Waypoint")
        location = waypoint.find("Location") if waypoint is not None else None
        if role is None or waypoint is None or location is None:
            raise TaskFileError(f"point {i + 1} of the task has no type, waypoint or position")
        name = waypoint.get("name") or f"point {i + 1}"
        lat = _number(location, "latitude", name)
        lon = _number(location, "longitude", name)
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise TaskFileError(f"the position of {name} is impossible ({lat}, {lon})")
        points.append(TaskPoint(role, name, lat, lon, _zone(element.find("ObservationZone"),
                                                             name)))  # fmt: skip
    if points and (points[0].role != START or points[-1].role != FINISH):
        raise TaskFileError("the task must begin with a start and end with a finish")
    task_type = (root.get("type") or "").upper()
    has_area = any((p.get("type") or "").lower() == "area" for p in root.findall("Point"))
    finish_min = _number(root, "finish_min_height", "the task") if root.get(
        "finish_min_height") else None  # fmt: skip
    above_ground = (root.get("finish_min_height_ref") or "AGL").upper() != "MSL"
    min_time = root.get("aat_min_time")
    time_s = float(min_time) if min_time and min_time.replace(".", "", 1).isdigit() else None
    return check_task(
        Task(
            root.get("name") or "task",
            tuple(points),
            task_type in AAT_TYPES or has_area,
            time_s if time_s else None,
            finish_min_m=finish_min if finish_min else None,
            finish_min_above_ground=above_ground,
        )
    )


def read_tsk(path: Path) -> Task:
    size = path.stat().st_size
    if size > MAX_FILE_BYTES:
        raise TaskFileError(f"{path.name} is {size} bytes; a task file is much smaller")
    return parse_tsk(path.read_bytes().decode("utf-8-sig", errors="replace"))


def read_task(path: Path) -> Task:
    """A ``.cup`` task (SeeYou) or ``.tsk`` (XCSoar); ``TaskFileError`` names any problem."""
    if not path.is_file():
        raise TaskFileError(f"{path} does not exist")
    suffix = path.suffix.lower()
    if suffix == ".cup":
        return read_cup_task(path)
    if suffix == ".tsk":
        return read_tsk(path)
    raise TaskFileError(f"{path.name}: expected a .cup or .tsk task file")
