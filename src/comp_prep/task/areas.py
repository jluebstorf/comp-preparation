"""The turn areas of an assigned area task (AAT) and the depth line through each (spec 006,
AC10-AC11).

An area is a cylinder or a sector (both sides known), with an optional inner hole. A SeeYou
sector without a fixed direction is turned from its neighbours: a symmetric sector opens away
from both legs (outward). Other orientations (to next / previous / start), lines and keyholes
are not AAT areas the tool can read: ``areas_of`` refuses them with a plain message (AC10).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from comp_prep.geo.geometry import bearing_deg, destination, distance_m, inside_area
from comp_prep.task.model import CYLINDER, SECTOR, SYMMETRIC, Task, TaskFileError, TaskPoint

Point = tuple[float, float]


def mean_bearing(a: float, b: float) -> float | None:
    """The bearing half-way between ``a`` and ``b``; None if they point opposite ways."""
    x = math.sin(math.radians(a)) + math.sin(math.radians(b))
    y = math.cos(math.radians(a)) + math.cos(math.radians(b))
    if math.hypot(x, y) < 1e-6:
        return None
    return math.degrees(math.atan2(x, y)) % 360.0


def _angle_between(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


@dataclass(frozen=True)
class Area:
    index: int  # among the turnpoints (0-based)
    name: str
    centre: Point
    outer_m: float
    inner_m: float
    sides: tuple[float, float] | None  # clockwise from first to second; None: full circle
    axis_deg: float  # the depth direction: away from both legs (a sector: its middle)

    def contains(self, point: Point) -> bool:
        return inside_area(point[0], point[1], self.centre, self.outer_m + 1.0,
                           max(0.0, self.inner_m - 1.0), self.sides)  # fmt: skip

    def room_m(self, point: Point) -> float:
        """How far ``point`` is from the area's edge (0 outside or on it)."""
        if not self.contains(point):
            return 0.0
        d = distance_m(*self.centre, *point)
        room = self.outer_m - d
        if self.inner_m > 0:
            room = min(room, d - self.inner_m)
        if self.sides is not None and d == 0:
            return 0.0  # the tip of a sector: right beside both sides
        if self.sides is not None:
            bearing = bearing_deg(*self.centre, *point)
            off = min(
                _angle_between(bearing, self.sides[0]), _angle_between(bearing, self.sides[1])
            )
            room = min(room, d * math.sin(math.radians(min(off, 90.0))))
        return max(0.0, room)

    def depth_points(self, fractions: tuple[float, ...]) -> list[tuple[float, Point]]:
        """Points on the depth line (0 = the edge nearest the route, 1 = full depth) that lie
        inside the area, with their fraction."""
        if self.sides is None:
            near_m, far_m = -self.outer_m, self.outer_m
        else:
            near_m, far_m = self.inner_m, self.outer_m
        out = []
        for f in fractions:
            along = near_m + f * (far_m - near_m)
            bearing = self.axis_deg if along >= 0 else (self.axis_deg + 180.0) % 360.0
            point = destination(*self.centre, bearing, abs(along))
            if self.contains(point):
                out.append((f, point))
        return out


def _outward(tp: TaskPoint, before: TaskPoint, after: TaskPoint) -> float:
    to_before = bearing_deg(tp.lat_deg, tp.lon_deg, before.lat_deg, before.lon_deg)
    to_after = bearing_deg(tp.lat_deg, tp.lon_deg, after.lat_deg, after.lon_deg)
    inward = mean_bearing(to_before, to_after)
    if inward is None:  # the legs run straight through: either side is as deep
        return (bearing_deg(before.lat_deg, before.lon_deg, after.lat_deg, after.lon_deg)
                + 90.0) % 360.0  # fmt: skip
    return (inward + 180.0) % 360.0


def areas_of(task: Task) -> list[Area]:
    """Every turnpoint of an AAT as an area; ``TaskFileError`` for a shape it cannot read."""
    areas = []
    for i, tp in enumerate(task.turnpoints):
        before, after = task.points[i], task.points[i + 2]
        zone = tp.zone
        sides: tuple[float, float] | None = None
        if zone.kind == CYLINDER:
            axis = _outward(tp, before, after)
        elif (
            zone.kind == SECTOR
            and zone.start_radial_deg is not None
            and (zone.end_radial_deg is not None)
        ):
            sides = (zone.start_radial_deg, zone.end_radial_deg)
            width = (sides[1] - sides[0]) % 360.0 or 360.0
            axis = (sides[0] + width / 2) % 360.0
        elif zone.kind == SECTOR and zone.orientation == SYMMETRIC and zone.half_angle_deg:
            axis = _outward(tp, before, after)
            sides = ((axis - zone.half_angle_deg) % 360.0, (axis + zone.half_angle_deg) % 360.0)
        else:
            how = f" ({zone.orientation})" if zone.orientation else ""
            raise TaskFileError(
                f"the area of {tp.name} is a {zone.text()}{how}: only cylinders and sectors "
                "with known sides (or symmetric sectors) are understood as AAT areas"
            )
        areas.append(Area(i, tp.name, (tp.lat_deg, tp.lon_deg), zone.radius_m,
                          zone.inner_radius_m, sides, axis))  # fmt: skip
    return areas
