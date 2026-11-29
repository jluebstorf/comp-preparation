"""Turn the files in ``data/inbox/<competition>/`` into one catalogue.

The catalogue is rebuilt from scratch on every run, so the same files always give the same result
and adding pages never creates duplicates. Files that cannot be read are reported with a reason
and are never partly used or guessed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from comp_prep.catalogue.gliders import wingspan_m
from comp_prep.catalogue.igc_header import parse_igc_name, read_igc_header
from comp_prep.catalogue.models import (
    KIND_OTHER_SOARINGSPOT,
    Contest,
    FlightResult,
    OverviewEntry,
    ParsedPage,
    PilotEntry,
    TaskDay,
    TaskDetail,
)
from comp_prep.catalogue.soaringspot import PageError, parse_page

PAGE_SUFFIXES = {".html", ".htm"}
IGNORED_NAMES = {".DS_Store", "Thumbs.db"}


@dataclass(frozen=True)
class Problem:
    """A file that was skipped. Shown to the PO by file name; the run then fails."""

    file: str
    reason: str


@dataclass(frozen=True)
class Notice:
    """Something worth knowing that does not stop the run (e.g. a News page that is not used)."""

    file: str
    message: str


@dataclass(frozen=True)
class FlightKey:
    """One physical flight: a pilot (by CN and glider) on one day of one competition. The same
    flight is often scored in several classes (e.g. Corsa and 15m Trials)."""

    contest_slug: str
    day: date
    cn: str


@dataclass(frozen=True)
class IgcMatch:
    file: str
    key: FlightKey
    warning: str | None


@dataclass
class Catalogue:
    contests: dict[str, Contest] = field(default_factory=dict)
    overview: dict[tuple[str, str, date], OverviewEntry] = field(default_factory=dict)
    pilots: list[PilotEntry] = field(default_factory=list)
    task_days: dict[tuple[str, str, int], TaskDay] = field(default_factory=dict)
    results: dict[tuple[str, str, int, str], FlightResult] = field(default_factory=dict)
    task_details: dict[tuple[str, str, int], TaskDetail] = field(default_factory=dict)
    igc_matches: list[IgcMatch] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)

    # --- derived views -----------------------------------------------------------------------

    def scored_results(self) -> list[FlightResult]:
        """Results on days that were flown and not cancelled, excluding did-not-fly/start."""
        flown = []
        for result in self.results.values():
            day = self.task_days.get((result.contest_slug, result.class_slug, result.task_number))
            if day is None or day.cancelled:
                continue
            if result.status in {"did_not_fly", "did_not_start"}:
                continue
            flown.append(result)
        return flown

    def flights(self) -> dict[FlightKey, list[FlightResult]]:
        """Unique flights (scored results grouped across classes)."""
        grouped: dict[FlightKey, list[FlightResult]] = {}
        for result in self.scored_results():
            key = FlightKey(result.contest_slug, result.day, result.cn.upper())
            grouped.setdefault(key, []).append(result)
        return grouped

    def matched_keys(self) -> set[FlightKey]:
        return {match.key for match in self.igc_matches}


def _relative(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def _files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.iterdir() if p.is_file() and p.name not in IGNORED_NAMES)


def build_catalogue(inbox: Path) -> Catalogue:
    """Read every competition folder under ``inbox``."""
    catalogue = Catalogue()
    for competition in sorted(p for p in inbox.iterdir() if p.is_dir()):
        _read_competition(catalogue, competition, inbox)
    return catalogue


def _read_competition(catalogue: Catalogue, folder: Path, inbox: Path) -> None:
    slugs: set[str] = set()
    for path in _files(folder / "pages"):
        name = _relative(path, inbox)
        if path.suffix.lower() not in PAGE_SUFFIXES:
            catalogue.problems.append(Problem(name, "not a saved web page (.html)"))
            continue
        try:
            page = parse_page(path.read_text(encoding="utf-8", errors="strict"))
        except UnicodeDecodeError:
            catalogue.problems.append(Problem(name, "the file is not readable text (UTF-8)"))
            continue
        except PageError as error:
            catalogue.problems.append(Problem(name, str(error)))
            continue
        if page.contest is not None:
            slugs.add(page.contest.slug)
        _add_page(catalogue, page, name)
    contest = None
    if len(slugs) == 1:
        contest = catalogue.contests[next(iter(slugs))]
    elif len(slugs) > 1:
        catalogue.problems.append(
            Problem(
                _relative(folder, inbox),
                "this folder holds pages from more than one competition; "
                "put each competition in its own folder",
            )
        )
    _match_igc_files(catalogue, folder, inbox, contest)


def _add_page(catalogue: Catalogue, page: ParsedPage, name: str) -> None:
    if page.contest is None:  # parse_page always sets it; guard for type checkers
        raise PageError("page without a competition header")
    catalogue.contests.setdefault(page.contest.slug, page.contest)
    if page.kind == KIND_OTHER_SOARINGSPOT:
        catalogue.notices.append(
            Notice(name, "a SoaringSpot page the catalogue does not use (e.g. News, Downloads)")
        )
    for entry in page.overview:
        catalogue.overview[(entry.contest_slug, entry.class_slug, entry.day)] = entry
    catalogue.pilots.extend(page.pilots)
    if page.task_day is not None:
        day = page.task_day
        catalogue.task_days[(day.contest_slug, day.class_slug, day.task_number)] = day
        for result in page.results:
            key = (result.contest_slug, result.class_slug, result.task_number, result.cn.upper())
            catalogue.results[key] = result
    if page.task_detail is not None:
        detail = page.task_detail
        catalogue.task_details[(detail.contest_slug, detail.class_slug, detail.task_number)] = (
            detail
        )


def _normalise_type(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _gliders_agree(header: str, results: Iterable[FlightResult]) -> bool:
    wanted = _normalise_type(header)
    if not wanted:
        return True  # nothing to compare against
    return any(
        wanted in _normalise_type(r.glider) or _normalise_type(r.glider) in wanted for r in results
    )


def _match_igc_files(
    catalogue: Catalogue, folder: Path, inbox: Path, contest: Contest | None
) -> None:
    files = _files(folder / "igc")
    if not files:
        return
    if contest is None or contest.year is None:
        for path in files:
            catalogue.problems.append(
                Problem(
                    _relative(path, inbox),
                    "cannot tell which competition this flight log belongs to: the folder "
                    "needs exactly one competition's saved pages",
                )
            )
        return
    flights = catalogue.flights()
    all_results: dict[FlightKey, list[FlightResult]] = {}
    for result in catalogue.results.values():
        key = FlightKey(result.contest_slug, result.day, result.cn.upper())
        all_results.setdefault(key, []).append(result)
    for path in files:
        _match_one(catalogue, path, inbox, contest, flights, all_results)


def _match_one(
    catalogue: Catalogue,
    path: Path,
    inbox: Path,
    contest: Contest,
    flights: dict[FlightKey, list[FlightResult]],
    all_results: dict[FlightKey, list[FlightResult]],
) -> None:
    name = _relative(path, inbox)
    if contest.year is None:  # checked by the caller
        return
    if path.suffix.lower() != ".igc":
        catalogue.problems.append(Problem(name, "not an IGC flight log (.igc)"))
        return
    parsed_name = parse_igc_name(path.name)
    if parsed_name is None:
        catalogue.problems.append(
            Problem(
                name,
                "the file name is not SoaringSpot's (like 68F_LEO.igc); keep the "
                "original name when downloading",
            )
        )
        return
    name_day = parsed_name.to_date(contest.year)
    if name_day is None:
        catalogue.problems.append(
            Problem(name, f"the date in the file name does not fit {contest.year}")
        )
        return
    try:
        header = read_igc_header(path)
    except (OSError, ValueError) as error:
        catalogue.problems.append(Problem(name, f"cannot read the flight log: {error}"))
        return
    if header.flight_date is not None and header.flight_date != name_day:
        catalogue.problems.append(
            Problem(name, f"the file name says {name_day} but the log says {header.flight_date}")
        )
        return
    if header.competition_id and header.competition_id != parsed_name.cn:
        catalogue.problems.append(
            Problem(
                name,
                f"the file name says competition number {parsed_name.cn} but the log says "
                f"{header.competition_id}",
            )
        )
        return
    key = FlightKey(contest.slug, name_day, parsed_name.cn)
    results = all_results.get(key)
    if not results:
        catalogue.problems.append(
            Problem(
                name,
                f"no result for {parsed_name.cn} on {name_day} in the saved pages; save that "
                "day's results page first",
            )
        )
        return
    warning = None
    if not _gliders_agree(header.glider_type, results):
        warning = f"glider in the log ({header.glider_type}) differs from the results page"
    if key not in flights:
        warning = (warning + "; " if warning else "") + (
            "the result for this flight is on a cancelled day or marked did-not-fly"
        )
    catalogue.igc_matches.append(IgcMatch(name, key, warning))


# --- filters and missing lists --------------------------------------------------------------------


@dataclass(frozen=True)
class GliderFilter:
    wingspan_m: float | None

    def accepts(self, glider: str) -> bool | None:
        """True/False, or None when the glider's span is unknown."""
        if self.wingspan_m is None:
            return True
        span = wingspan_m(glider)
        if span is None:
            return None
        return abs(span - self.wingspan_m) < 0.05


@dataclass
class MissingReport:
    daily_pages: list[OverviewEntry] = field(default_factory=list)
    task_pages: list[OverviewEntry] = field(default_factory=list)
    flight_logs: list[tuple[FlightKey, FlightResult]] = field(default_factory=list)
    unknown_gliders: set[str] = field(default_factory=set)


def missing_report(catalogue: Catalogue, glider_filter: GliderFilter) -> MissingReport:
    report = MissingReport()
    saved_daily = set(catalogue.task_days)
    # Several classes often fly the same task: one saved Task page covers all of them.
    covered_tasks = {
        _task_signature(catalogue.task_days[key])
        for key in catalogue.task_details
        if key in catalogue.task_days
    }
    for entry in sorted(catalogue.overview.values(), key=_overview_order):
        if entry.no_task or entry.task_number is None or entry.cancelled:
            continue
        key = (entry.contest_slug, entry.class_slug, entry.task_number)
        if entry.daily_path and key not in saved_daily:
            report.daily_pages.append(entry)
        day = catalogue.task_days.get(key)
        # Only once the daily page is saved do we know which classes share a task.
        if not entry.task_path or key in catalogue.task_details or day is None:
            continue
        signature = _task_signature(day)
        if signature in covered_tasks:
            continue
        covered_tasks.add(signature)  # list each distinct task once
        report.task_pages.append(entry)
    matched = catalogue.matched_keys()
    for flight_key, results in sorted(
        catalogue.flights().items(), key=lambda kv: _key_order(kv[0])
    ):
        glider = results[0].glider
        accepted = glider_filter.accepts(glider)
        if accepted is None:
            report.unknown_gliders.add(glider)
            continue
        if not accepted or flight_key in matched:
            continue
        with_link = next((r for r in results if r.igc_path), None)
        if with_link is not None:
            report.flight_logs.append((flight_key, with_link))
    return report


def _task_signature(day: TaskDay) -> tuple[str, date, tuple[str, ...]]:
    return (day.contest_slug, day.day, day.turnpoints)


def _overview_order(entry: OverviewEntry) -> tuple[str, str, date]:
    return (entry.contest_slug, entry.class_slug, entry.day)


def _key_order(key: FlightKey) -> tuple[str, date, str]:
    return (key.contest_slug, key.day, key.cn)
