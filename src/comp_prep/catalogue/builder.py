"""Turn the files in ``data/inbox/<competition>/`` into one catalogue.

The catalogue is rebuilt from scratch on every run, so the same files always give the same result
and adding pages never creates duplicates. A file that cannot be read is reported with a reason and
skipped as a whole; nothing is guessed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from comp_prep.catalogue.gliders import explicit_span_m, wingspan_m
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
MAX_PAGE_BYTES = 20_000_000
MAX_IGC_BYTES = 50_000_000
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
    """``warning``: something the PO should look at. ``notes``: expected, harmless differences
    (loggers are set up by pilots: glider names are free text, the CN may be from another
    glider or contest); kept in the database, only counted in the summary."""

    file: str
    key: FlightKey
    warning: str | None
    notes: tuple[str, ...] = ()


@dataclass
class Catalogue:
    contests: dict[str, Contest] = field(default_factory=dict)
    overview: dict[tuple[str, str, date], OverviewEntry] = field(default_factory=dict)
    pilots: dict[tuple[str, str, str], PilotEntry] = field(default_factory=dict)
    task_days: dict[tuple[str, str, int], TaskDay] = field(default_factory=dict)
    results: dict[tuple[str, str, int, str], FlightResult] = field(default_factory=dict)
    task_details: dict[tuple[str, str, int], TaskDetail] = field(default_factory=dict)
    igc_matches: list[IgcMatch] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)

    # --- derived views -----------------------------------------------------------------------

    def is_cancelled(self, contest_slug: str, class_slug: str, task_number: int) -> bool:
        """Cancelled if either the daily page or the overview says so."""
        day = self.task_days.get((contest_slug, class_slug, task_number))
        if day is not None and day.cancelled:
            return True
        return any(
            e.cancelled and e.task_number == task_number
            for e in self.overview.values()
            if e.contest_slug == contest_slug and e.class_slug == class_slug
        )

    def scored_results(self) -> list[FlightResult]:
        """Results on days that were flown and not cancelled, excluding did-not-fly/start."""
        flown = []
        for result in self.results.values():
            key = (result.contest_slug, result.class_slug, result.task_number)
            if key not in self.task_days or self.is_cancelled(*key) or result.task_number < 0:
                continue  # practice days (negative numbers) are not scored
            if result.status in {"did_not_fly", "did_not_start"}:
                continue
            flown.append(result)
        return flown

    def _grouped(self) -> dict[FlightKey, list[FlightResult]]:
        grouped: dict[FlightKey, list[FlightResult]] = {}
        for result in sorted(self.scored_results(), key=lambda r: r.class_slug):
            key = FlightKey(result.contest_slug, result.day, result.cn.upper())
            grouped.setdefault(key, []).append(result)
        return grouped

    def ambiguous_flights(self) -> list[FlightKey]:
        """Keys whose results (in different classes) name different pilots or gliders: they
        may be two different flights, so they are not merged or counted."""
        return [
            key
            for key, results in self._grouped().items()
            if len({r.pilot.casefold() for r in results}) > 1
            or not all(_same_glider(results[0].glider, r.glider) for r in results)
        ]

    def flights(self) -> dict[FlightKey, list[FlightResult]]:
        """Unique flights: scored results grouped across classes, ordered by class."""
        ambiguous = set(self.ambiguous_flights())
        return {k: v for k, v in self._grouped().items() if k not in ambiguous}

    def matched_keys(self) -> set[FlightKey]:
        return {match.key for match in self.igc_matches}


def flight_glider(results: list[FlightResult]) -> str:
    """The glider name to use for a flight: the first (by class) whose span is known."""
    known = [r.glider for r in results if wingspan_m(r.glider) is not None]
    return known[0] if known else results[0].glider


# Classes in which only 15 m gliders fly. PO, 2026-11-29: pilots often enter e.g. "LS 8-18" or
# "LS 3-17" but fly 15 m tips, so for 15 m and Standard classes the class decides first. Club
# classes also admit longer gliders (e.g. "DG 600 17m" in Club Italia), so there the name and type
# come first and the class is only a fallback.
_15M_CLASS = re.compile(r"15\s*m|standard|\bstd\b", re.IGNORECASE)
_CLUB_CLASS = re.compile(r"\bclub\b", re.IGNORECASE)


def _class_matches(pattern: re.Pattern[str], class_slug: str, class_name: str) -> bool:
    return bool(pattern.search(class_name) or pattern.search(class_slug.replace("-", " ")))


def is_15m_class(class_slug: str, class_name: str) -> bool:
    return _class_matches(_15M_CLASS, class_slug, class_name)


def flight_span(catalogue: Catalogue, results: list[FlightResult]) -> tuple[float | None, str]:
    """Wingspan of one flight and where it comes from, in this order:
    1. scored in a 15 m or Standard class - 15 m, "class";
    2. a span written in the glider name ("DG 600 17m") - "name";
    3. a well-known type with a single span ("Ventus-2a") - "type";
    4. scored in a Club class - 15 m, "class";
    otherwise unknown, and the PO is asked to classify it."""

    def class_name(result: FlightResult) -> str:
        day = catalogue.task_days.get((result.contest_slug, result.class_slug, result.task_number))
        return day.class_name if day else ""

    if any(is_15m_class(r.class_slug, class_name(r)) for r in results):
        return 15.0, "class"
    for result in results:
        explicit = explicit_span_m(result.glider)
        if explicit is not None:
            return explicit, "name"
    for result in results:
        span = wingspan_m(result.glider)
        if span is not None:
            return span, "type"
    if any(_class_matches(_CLUB_CLASS, r.class_slug, class_name(r)) for r in results):
        return 15.0, "class"
    return None, "unknown"


def flight_id(key: FlightKey) -> str:
    return f"{key.contest_slug}|{key.day.isoformat()}|{key.cn}"


def _same_glider(a: str, b: str) -> bool:
    na, nb = _normalise_type(a), _normalise_type(b)
    return na in nb or nb in na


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
    for stray in _files(inbox):
        catalogue.notices.append(
            Notice(stray.name, "not inside a competition folder, so it is not read")
        )
    for competition in sorted(p for p in inbox.iterdir() if p.is_dir()):
        _read_competition(catalogue, competition, inbox)
    for key in catalogue.ambiguous_flights():
        catalogue.problems.append(
            Problem(
                f"{key.contest_slug} {key.day} CN {key.cn}",
                "this competition number has different pilots or gliders in different classes "
                "on the same day, so the flights cannot be told apart; they are not counted",
            )
        )
    _check_handicap_scales(catalogue)
    return catalogue


def _check_handicap_scales(catalogue: Catalogue) -> None:
    """Within one class all handicaps must be on one scale (factor like 1.065 or index like
    115). A mix means the page or the scale rule is wrong, and numbers must not be compared."""
    scales: dict[tuple[str, str], set[str]] = {}
    for r in catalogue.results.values():
        scale = handicap_scale(r.handicap_raw)
        if scale is not None:
            scales.setdefault((r.contest_slug, r.class_slug), set()).add(scale)
    for (contest, cls), found in sorted(scales.items()):
        if len(found) > 1:
            catalogue.problems.append(
                Problem(f"{contest} {cls}", "handicaps in this class mix different scales")
            )


def handicap_value(raw: str) -> float | None:
    try:
        return float(raw.replace(",", "."))
    except ValueError:
        return None


def handicap_scale(raw: str) -> str | None:
    """'factor' (e.g. Italian club list 1.065) or 'index' (e.g. 115). Index handicaps from
    different classes may come from different lists: compare them only within one class."""
    value = handicap_value(raw)
    if value is None:
        return None
    return "factor" if value < 10 else "index"


def _read_competition(catalogue: Catalogue, folder: Path, inbox: Path) -> None:
    slugs: set[str] = set()
    for path in _files(folder / "pages"):
        name = _relative(path, inbox)
        if path.suffix.lower() not in PAGE_SUFFIXES:
            catalogue.problems.append(Problem(name, "not a saved web page (.html)"))
            continue
        try:
            if path.stat().st_size > MAX_PAGE_BYTES:
                catalogue.problems.append(Problem(name, "far too large to be a saved page"))
                continue
            page = parse_page(path.read_text(encoding="utf-8", errors="strict"))
        except UnicodeDecodeError:
            catalogue.problems.append(Problem(name, "the file is not readable text (UTF-8)"))
            continue
        except OSError as error:
            catalogue.problems.append(Problem(name, f"cannot open the file ({error.strerror})"))
            continue
        except PageError as error:
            catalogue.problems.append(Problem(name, str(error)))
            continue
        if page.contest is not None:
            slugs.add(page.contest.slug)
        _add_page(catalogue, page, name)
    for stray in _files(folder):
        catalogue.notices.append(
            Notice(
                _relative(stray, inbox), "not inside pages/, igc/ or downloads/, so it is not read"
            )
        )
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
    for pilot in page.pilots:
        catalogue.pilots[(pilot.contest_slug, pilot.class_name, pilot.cn.upper())] = pilot
    if page.task_day is not None:
        day = page.task_day
        day_key = (day.contest_slug, day.class_slug, day.task_number)
        previous = catalogue.task_days.get(day_key)
        if previous is not None and _page_results(catalogue, day_key) != sorted(
            page.results, key=_cn
        ):
            catalogue.problems.append(
                Problem(
                    name,
                    "a second, different copy of an already saved results page (e.g. "
                    "provisional and official); keep only the latest copy",
                )
            )
            return
        catalogue.task_days[day_key] = day
        for result in page.results:
            key = (result.contest_slug, result.class_slug, result.task_number, result.cn.upper())
            catalogue.results[key] = result
    if page.task_detail is not None:
        detail = page.task_detail
        catalogue.task_details[(detail.contest_slug, detail.class_slug, detail.task_number)] = (
            detail
        )


def _cn(result: FlightResult) -> str:
    return result.cn.upper()


def _page_results(catalogue: Catalogue, day_key: tuple[str, str, int]) -> list[FlightResult]:
    return sorted((r for k, r in catalogue.results.items() if k[:3] == day_key), key=_cn)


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
    seen: dict[FlightKey, str] = {}
    unique = []
    for match in catalogue.igc_matches:
        if match.key in seen:
            catalogue.problems.append(
                Problem(match.file, f"a second flight log for the same flight as {seen[match.key]}")
            )
            continue
        seen[match.key] = match.file
        unique.append(match)
    catalogue.igc_matches = unique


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
        if path.stat().st_size > MAX_IGC_BYTES:
            catalogue.problems.append(Problem(name, "far too large to be a flight log"))
            return
        header = read_igc_header(path)
    except (OSError, ValueError) as error:
        catalogue.problems.append(Problem(name, f"cannot read the flight log: {error}"))
        return
    if header.flight_date is not None and header.flight_date != name_day:
        catalogue.problems.append(
            Problem(name, f"the file name says {name_day} but the log says {header.flight_date}")
        )
        return
    notes: list[str] = []
    if header.competition_id and header.competition_id != parsed_name.cn:
        # SoaringSpot's file name comes from the results row it was downloaded from; the CN in
        # the logger is typed by the pilot and is often left from another glider or contest.
        notes.append(f"logger competition number {header.competition_id}")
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
    if not _gliders_agree(header.glider_type, results):
        notes.append(f"logger glider name {header.glider_type}")
    warning = None
    if key not in flights:
        warning = "this flight is on a cancelled or practice day, or marked did-not-fly/start"
    catalogue.igc_matches.append(IgcMatch(name, key, warning, tuple(notes)))


# --- filters and missing lists --------------------------------------------------------------------


@dataclass(frozen=True)
class GliderFilter:
    wingspan_m: float | None

    def accepts(self, span: float | None) -> bool | None:
        """True/False, or None when the flight's span is unknown."""
        if self.wingspan_m is None:
            return True
        if span is None:
            return None
        return abs(span - self.wingspan_m) < 0.05


@dataclass
class MissingReport:
    daily_pages: list[OverviewEntry] = field(default_factory=list)
    task_pages: list[OverviewEntry] = field(default_factory=list)
    flight_logs: list[tuple[FlightKey, FlightResult]] = field(default_factory=list)
    unknown_gliders: set[str] = field(default_factory=set)
    # Classes without any saved daily page: listed once, not day by day (PO, 2026-11-29).
    not_started: dict[str, list[str]] = field(default_factory=dict)


def missing_report(catalogue: Catalogue, glider_filter: GliderFilter) -> MissingReport:
    report = MissingReport()
    saved_daily = set(catalogue.task_days)
    started_classes = {(d.contest_slug, d.class_slug) for d in catalogue.task_days.values()}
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
        started = (entry.contest_slug, entry.class_slug) in started_classes
        if entry.daily_path and key not in saved_daily and started:
            report.daily_pages.append(entry)
        elif not started:
            names = report.not_started.setdefault(entry.contest_slug, [])
            if entry.class_name not in names:
                names.append(entry.class_name)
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
        glider = flight_glider(results)
        accepted = glider_filter.accepts(flight_span(catalogue, results)[0])
        if accepted is None:
            report.unknown_gliders.add(glider)
            continue
        if not accepted or flight_key in matched:
            continue
        with_link = next((r for r in results if r.igc_path), None)
        if with_link is not None:
            report.flight_logs.append((flight_key, with_link))
    return report


def _task_signature(day: TaskDay) -> tuple[object, ...]:
    return (
        day.contest_slug,
        day.day,
        day.turnpoints,
        day.task_type,
        day.distance_km,
        day.distance_min_km,
        day.distance_max_km,
        day.duration_text,
    )


def _overview_order(entry: OverviewEntry) -> tuple[str, str, date]:
    return (entry.contest_slug, entry.class_slug, entry.day)


def _key_order(key: FlightKey) -> tuple[str, date, str]:
    return (key.contest_slug, key.day, key.cn)
