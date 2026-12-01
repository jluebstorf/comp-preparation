"""The day's task as read from a task file (spec 006, AC1)."""

from __future__ import annotations

import itertools
from dataclasses import dataclass

from comp_prep.geo.geometry import distance_m

START = "start"
TURN = "turn"
FINISH = "finish"

LINE = "line"
CYLINDER = "cylinder"
SECTOR = "sector"  # any other shape (FAI sector, keyhole, ...): the planner turns at the point


class TaskFileError(ValueError):
    """The task file cannot be used; the message names the problem in plain words."""


# How a SeeYou sector is turned when the file gives no fixed direction (ObsZone Style 1-4)
SYMMETRIC = "symmetric"
TO_NEXT = "to next"
TO_PREVIOUS = "to previous"
TO_START = "to start"


@dataclass(frozen=True)
class Zone:
    kind: str  # LINE, CYLINDER or SECTOR
    radius_m: float  # cylinder/sector radius; for a line: half its length
    inner_radius_m: float = 0.0  # a sector or cylinder with a hole (annular), 0 = none
    # A sector's sides, clockwise from start to end (true bearings from the point), when known
    start_radial_deg: float | None = None
    end_radial_deg: float | None = None
    # Otherwise (SeeYou styles 1-4) how it is turned, and its half angle
    orientation: str = ""
    half_angle_deg: float | None = None

    def text(self) -> str:
        if self.kind == LINE:
            return f"line {2 * self.radius_m / 1000:g} km"
        if self.kind == CYLINDER:
            return f"cylinder {self.radius_m / 1000:g} km"
        sides = ""
        if self.start_radial_deg is not None and self.end_radial_deg is not None:
            sides = f" {self.start_radial_deg:.0f}-{self.end_radial_deg:.0f} deg"
        return f"sector {self.radius_m / 1000:g} km{sides}"


@dataclass(frozen=True)
class TaskPoint:
    role: str  # START, TURN or FINISH
    name: str
    lat_deg: float
    lon_deg: float
    zone: Zone


@dataclass(frozen=True)
class Task:
    name: str
    points: tuple[TaskPoint, ...]  # start, turnpoints in order, finish
    aat: bool  # assigned area task (step 2 of spec 006)
    task_time_s: float | None  # AAT minimum time, if given
    warnings: tuple[str, ...] = ()
    finish_min_m: float | None = None  # minimum finish height, if the task sets one
    finish_min_above_ground: bool = False  # True: finish_min_m is above the finish's terrain

    @property
    def turnpoints(self) -> tuple[TaskPoint, ...]:
        return self.points[1:-1]

    def leg_lengths_m(self) -> list[float]:
        """Centre to centre (as the organisers' task distance before zone corrections)."""
        return [
            distance_m(a.lat_deg, a.lon_deg, b.lat_deg, b.lon_deg)
            for a, b in itertools.pairwise(self.points)
        ]

    @property
    def distance_m(self) -> float:
        return sum(self.leg_lengths_m())


def check_task(task: Task) -> Task:
    """A task needs a start, at least one turnpoint and a finish, each with a sane zone."""
    if len(task.points) < 3:
        raise TaskFileError(
            f"task '{task.name}' has {len(task.points)} point(s); a start, at least one "
            "turnpoint and a finish are needed"
        )
    if task.finish_min_m is not None and not 0 < task.finish_min_m <= 5000:
        raise TaskFileError(
            f"the minimum finish height {task.finish_min_m:.0f} m is impossible (0-5000 m)"
        )
    for point in task.points:
        if not 0 < point.zone.radius_m <= 100_000:
            raise TaskFileError(
                f"the zone of {point.name} has a size of {point.zone.radius_m:.0f} m; "
                "expected more than 0 and at most 100 km"
            )
    return task
