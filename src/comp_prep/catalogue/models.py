"""Plain data records for the catalogue. Pilot names live only in these in-memory records and in
the git-ignored database under ``data/``; they are never logged or printed."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Contest:
    slug: str
    soaringspot_id: int | None
    name: str
    location: str
    dates_text: str

    @property
    def year(self) -> int | None:
        tail = self.slug.rsplit("-", 1)[-1]
        return int(tail) if tail.isdigit() and len(tail) == 4 else None


@dataclass(frozen=True)
class OverviewEntry:
    """One row of the Tasks & Results overview: a class on a date."""

    contest_slug: str
    class_slug: str
    class_name: str
    day: date
    task_number: int | None
    no_task: bool
    cancelled: bool
    daily_path: str | None
    task_path: str | None


@dataclass(frozen=True)
class PilotEntry:
    contest_slug: str
    class_name: str
    cn: str
    pilot: str
    club: str
    glider: str
    handicap_raw: str


@dataclass(frozen=True)
class TaskDay:
    """Task information shown at the top of a daily results page."""

    contest_slug: str
    class_slug: str
    class_name: str
    task_number: int
    day: date
    result_status: str
    cancelled: bool
    task_type: str | None
    distance_km: float | None
    distance_min_km: float | None
    distance_max_km: float | None
    duration_text: str | None
    turnpoints: tuple[str, ...]
    daily_path: str


@dataclass(frozen=True)
class FlightResult:
    """One pilot's row on a daily results page (one class, one task)."""

    contest_slug: str
    class_slug: str
    task_number: int
    day: date
    rank_text: str
    status: str
    cn: str
    pilot: str
    club: str
    glider: str
    handicap_raw: str
    start_time: str | None
    finish_time: str | None
    duration_s: int | None
    speed_kmh: float | None
    distance_km: float | None
    points: int | None
    notes: tuple[str, ...]
    igc_path: str | None


@dataclass(frozen=True)
class TaskPoint:
    name: str
    lat_deg: float
    lon_deg: float
    elevation_m: float | None
    point_type: str
    zone: str


@dataclass(frozen=True)
class TaskDetail:
    """Contents of a Task tab page: exact turnpoints, zones and the day's notes."""

    contest_slug: str
    class_slug: str
    task_number: int
    day: date
    task_path: str
    qnh_hpa: int | None
    no_start_before: str | None
    notes: tuple[str, ...]
    inactive_airspaces: str | None
    points: tuple[TaskPoint, ...]


@dataclass
class ParsedPage:
    """Everything read from one saved page. ``kind`` is one of the KIND_* constants."""

    kind: str
    contest: Contest | None = None
    overview: list[OverviewEntry] = field(default_factory=list)
    pilots: list[PilotEntry] = field(default_factory=list)
    task_day: TaskDay | None = None
    results: list[FlightResult] = field(default_factory=list)
    task_detail: TaskDetail | None = None


KIND_OVERVIEW = "overview"
KIND_PILOTS = "pilots"
KIND_DAILY = "daily"
KIND_TASK = "task"
KIND_OTHER_SOARINGSPOT = "other-soaringspot"
