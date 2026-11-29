"""Read SoaringSpot pages saved from a browser ("Webpage, HTML only").

Every value comes from the page itself. When a page does not have the expected structure, a
``PageError`` is raised with a plain reason; nothing is guessed or filled in.
"""

from __future__ import annotations

import json
import math
import re
from datetime import date, datetime

from bs4 import BeautifulSoup, Tag

from comp_prep.catalogue.models import (
    KIND_DAILY,
    KIND_OTHER_SOARINGSPOT,
    KIND_OVERVIEW,
    KIND_PILOTS,
    KIND_TASK,
    Contest,
    FlightResult,
    OverviewEntry,
    ParsedPage,
    PilotEntry,
    TaskDay,
    TaskDetail,
    TaskPoint,
)


class PageError(ValueError):
    """The file is not a SoaringSpot page the catalogue can read. The message says why."""


_TASK_PATH = re.compile(
    r"^/[a-z_]+/(?P<contest>[^/]+)/(?:results|tasks)/(?P<cls>[^/]+)/"
    r"(?P<kind>task|practice)-(?P<num>\d+)-on-(?P<day>\d{4}-\d{2}-\d{2})(?:/(?:daily|total))?$"
)
_CLASS_PATH = re.compile(r"^/[a-z_]+/[^/]+/results/(?P<cls>[^/]+)$")
_IGC_HREF = re.compile(r'href="(/[a-z_]+/download-contest-flight/[0-9-]+)\?dl=1"')
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_CHALLENGE_MARKERS = ("Just a moment...", "challenge-platform", "Enable JavaScript and cookies")


def parse_page(html: str) -> ParsedPage:
    """Recognise the page type and read it. Raises ``PageError`` if it cannot be read."""
    if any(marker in html for marker in _CHALLENGE_MARKERS) and "contest-title" not in html:
        raise PageError("this is the Cloudflare 'prove you're human' page, not a SoaringSpot page")
    soup = BeautifulSoup(html, "html.parser")
    contest = _parse_contest(soup, html)
    if soup.select_one("table.result-daily") is not None:
        task_day, results = _parse_daily(soup, contest)
        return ParsedPage(KIND_DAILY, contest, task_day=task_day, results=results)
    if soup.select_one("table.result-overview") is not None:
        return ParsedPage(KIND_OVERVIEW, contest, overview=_parse_overview(soup, contest))
    if soup.select_one("table.pilot") is not None:
        return ParsedPage(KIND_PILOTS, contest, pilots=_parse_pilots(soup, contest))
    if soup.select_one("table.task") is not None:
        return ParsedPage(KIND_TASK, contest, task_detail=_parse_task(soup, html, contest))
    if soup.select_one("ul.task-navigation") is not None:
        raise PageError(
            "a results or task page whose table the tool cannot read (maybe saved before it "
            "finished loading, or SoaringSpot changed its layout)"
        )
    return ParsedPage(KIND_OTHER_SOARINGSPOT, contest)


# --- helpers -------------------------------------------------------------------------------------


def _text(node: Tag | None) -> str:
    return " ".join(node.get_text(" ").split()) if node is not None else ""


def _attr(node: Tag, name: str) -> str:
    value = node.get(name)
    if value is None:
        return ""
    return value if isinstance(value, str) else " ".join(value)


def _float_or_none(text: str) -> float | None:
    match = _NUMBER.search(text.replace(",", ""))
    return float(match.group()) if match else None


def _parse_date(text: str, fmt: str) -> date:
    """Messages never echo the cell text: a shifted layout could put a name there."""
    try:
        return datetime.strptime(text, fmt).date()
    except ValueError as error:
        raise PageError("a date on the page is not in the expected format") from error


def _parse_day(text: str) -> date:
    return _parse_date(text, "%Y-%m-%d")


def _parse_contest(soup: BeautifulSoup, html: str) -> Contest:
    link = soup.select_one("div.contest-title h1 a")
    if link is None:
        raise PageError("no SoaringSpot competition header found (not a saved SoaringSpot page)")
    parts = [p for p in _attr(link, "href").split("/") if p]
    if len(parts) < 2:
        raise PageError("the competition header has no competition address")
    id_match = re.search(r"'contest':\s*(\d+)", html)
    return Contest(
        slug=parts[1],
        soaringspot_id=int(id_match.group(1)) if id_match else None,
        name=_text(link),
        location=_text(soup.select_one("div.contest-title span.location")).rstrip(", "),
        dates_text=_text(soup.select_one("div.contest-title span.date")),
    )


def _active_tab_path(soup: BeautifulSoup) -> str:
    link = soup.select_one("ul.task-navigation li.active a")
    if link is None:
        raise PageError("the page has no Task/Daily/Total tabs, so its task cannot be identified")
    return _attr(link, "href")


def _task_identity(path: str, contest: Contest) -> tuple[str, int, date]:
    match = _TASK_PATH.match(path)
    if match is None:
        raise PageError(f"unexpected task address on the page: {path!r}")
    if match["contest"] != contest.slug:
        raise PageError("the task address belongs to a different competition than the header")
    # Practice days get negative numbers (practice 1 -> -1) so they never collide with tasks.
    number = int(match["num"]) * (-1 if match["kind"] == "practice" else 1)
    return match["cls"], number, _parse_day(match["day"])


# --- daily results -------------------------------------------------------------------------------


def _info(soup: BeautifulSoup, css_class: str) -> str:
    node = soup.select_one(f"div.result-info.{css_class}")
    if node is None:
        return ""
    spans = node.find_all("span", recursive=False)
    return _text(spans[-1]) if spans else ""


def _parse_distance(text: str) -> tuple[float | None, float | None, float | None]:
    """'320.23 km' -> (320.23, None, None); AAT '267.08 km / 423.44 km (344.61 km)' ->
    (344.61 nominal, 267.08 min, 423.44 max)."""
    numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))]
    if len(numbers) == 1:
        return numbers[0], None, None
    if len(numbers) == 3:
        return numbers[2], numbers[0], numbers[1]
    if not numbers:
        return None, None, None
    raise PageError(f"task distance in an unknown format: {text!r}")


def _legend(soup: BeautifulSoup) -> dict[str, str]:
    legend: dict[str, str] = {}
    for node in soup.select("div.legend"):
        spans = node.find_all("span")
        if len(spans) >= 2:
            legend[_text(spans[0])] = _text(spans[1]).lstrip("= ").strip()
    return legend


def _comments(soup: BeautifulSoup) -> dict[str, list[str]]:
    comments: dict[str, list[str]] = {}
    for node in soup.select("div.result-comment"):
        spans = node.find_all("span")
        if len(spans) >= 2:
            comments.setdefault(_text(spans[0]), []).append(_text(spans[1]).lstrip("- ").strip())
    return comments


def _status(rank_text: str, speed_kmh: float | None, legend: dict[str, str]) -> str:
    if rank_text.rstrip(".").isdigit():
        return "finished" if speed_kmh else "not_finished"
    meaning = legend.get(rank_text, "").lower()
    if "did not fly" in meaning:
        return "did_not_fly"
    if "did not start" in meaning:
        return "did_not_start"
    if "disqualif" in meaning:
        return "disqualified"
    return f"other:{rank_text}"


def _cell_value(cell: Tag) -> str:
    return _attr(cell, "data-value")


def _parse_daily(soup: BeautifulSoup, contest: Contest) -> tuple[TaskDay, list[FlightResult]]:
    path = _active_tab_path(soup)
    class_slug, number, day = _task_identity(path, contest)
    title = _text(soup.select_one("div.title-action h2"))
    title_match = re.match(r"(?i)(?P<status>.*?)\s*results for (?P<cls>.+?) on ", title)
    if title_match is None:
        raise PageError(f"unexpected results title: {title!r}")
    nominal, d_min, d_max = _parse_distance(_info(soup, "task-distance"))
    task_info = _info(soup, "task-info")
    task_type = task_info.split(",")[0].strip() or None
    turnpoints = tuple(t.strip() for t in _info(soup, "task-turnpoints").split(" - ") if t.strip())
    cancelled = "task cancelled" in title.lower()
    if not cancelled and (not turnpoints or nominal is None or task_type is None):
        raise PageError("the task description (turnpoints, distance or type) is missing")
    task_day = TaskDay(
        contest_slug=contest.slug,
        class_slug=class_slug,
        class_name=title_match["cls"],
        task_number=number,
        day=day,
        result_status=title_match["status"].strip().lower() or "not stated",
        cancelled=cancelled,
        task_type=task_type,
        distance_km=nominal,
        distance_min_km=d_min,
        distance_max_km=d_max,
        duration_text=_info(soup, "task-duration") or None,
        turnpoints=turnpoints,
        daily_path=path,
    )
    table = soup.select_one("table.result-daily")
    if table is None:  # checked by the caller
        raise PageError("no results table")
    headers = [_text(th) for th in table.select("thead th")]
    expected = ["#", "CN", "Contestant", "Glider", "Handicap", "Speed", "Distance", "Points"]
    missing = [h for h in expected if h not in headers]
    if missing:
        raise PageError(f"results table is missing the columns {missing}")
    col = {name: headers.index(name) for name in headers}
    legend, comments = _legend(soup), _comments(soup)
    results = [
        _parse_result_row(row, col, task_day, legend, comments) for row in table.select("tbody tr")
    ]
    if not results and not cancelled:
        raise PageError("the results table has no rows (maybe saved before it finished loading)")
    cns = [r.cn.upper() for r in results]
    if "" in cns or len(set(cns)) != len(cns):
        raise PageError("the results table has an empty or repeated competition number")
    return task_day, results


def _parse_result_row(
    row: Tag,
    col: dict[str, int],
    task_day: TaskDay,
    legend: dict[str, str],
    comments: dict[str, list[str]],
) -> FlightResult:
    cells = row.find_all("td", recursive=False)
    if len(cells) < len(col):
        raise PageError("a results row has fewer cells than the table header")

    def cell(name: str) -> Tag | None:
        return cells[col[name]] if name in col else None

    def text(name: str) -> str:
        node = cell(name)
        return _text(node) if node is not None else ""

    def seconds(name: str) -> int | None:
        node = cell(name)
        value = _cell_value(node) if node is not None else ""
        if not value or value == "0":
            return None
        if not value.isdigit():
            raise PageError(f"unreadable {name} value in a results row")
        return int(value)

    rank_text = text("#")
    speed = _float_or_none(text("Speed")) if text("Speed") else None
    cn_cell = cell("CN")
    if cn_cell is None:
        raise PageError("a results row has no CN cell")
    igc = _IGC_HREF.search(str(cn_cell).replace("&quot;", '"'))
    cn = text("CN")
    notes = list(comments.get(cn, []))
    points_cell = cell("Points")
    if points_cell is not None:
        notes += [_attr(i, "data-content") for i in points_cell.select("i.penalty-points")]
    points_text = text("Points").replace(",", "")
    if points_text and not re.fullmatch(r"-?\d+", points_text):
        raise PageError("unreadable points value in a results row")
    return FlightResult(
        contest_slug=task_day.contest_slug,
        class_slug=task_day.class_slug,
        task_number=task_day.task_number,
        day=task_day.day,
        rank_text=rank_text,
        status=_status(rank_text, speed, legend),
        cn=cn,
        pilot=text("Contestant"),
        club=text("Club"),
        glider=text("Glider"),
        handicap_raw=text("Handicap"),
        start_time=text("Start") or None,
        finish_time=text("Finish") or None,
        duration_s=seconds("Time"),
        speed_kmh=speed,
        distance_km=_float_or_none(text("Distance")) if text("Distance") else None,
        points=int(points_text) if points_text else None,
        notes=tuple(dict.fromkeys(n for n in notes if n)),
        igc_path=igc.group(1) if igc else None,
    )


# --- overview ------------------------------------------------------------------------------------


def _parse_overview(soup: BeautifulSoup, contest: Contest) -> list[OverviewEntry]:
    entries: list[OverviewEntry] = []
    for table in soup.select("table.result-overview"):
        head = table.select_one("thead th a")
        if head is None:
            raise PageError("a class block in the overview has no class name")
        class_match = _CLASS_PATH.match(_attr(head, "href"))
        if class_match is None:
            raise PageError(f"unexpected class address: {_attr(head, 'href')!r}")
        rows = table.select("tbody tr")
        if not rows:
            raise PageError("a class block in the overview has no days")
        for row in rows:
            entries.append(_parse_overview_row(row, contest, class_match["cls"], _text(head)))
    return entries


def _parse_overview_row(row: Tag, contest: Contest, class_slug: str, name: str) -> OverviewEntry:
    cells = row.find_all("td", recursive=False)
    if not cells:
        raise PageError("an empty row in the overview")
    day = _parse_date(_text(cells[0]), "%d/%m/%Y")
    if len(cells) > 1 and "no-task" in (cells[1].get("class") or []):
        return OverviewEntry(contest.slug, class_slug, name, day, None, True, False, None, None)
    links = {_text(a): _attr(a, "href") for a in row.select("a")}
    task_link = next(
        (href for label, href in links.items() if label.startswith(("Task", "Practice"))), None
    )
    daily = links.get("Daily")
    reference = task_link or daily
    if reference is None:
        raise PageError(f"overview row for {day} has neither a task nor a results link")
    _, number, link_day = _task_identity(reference, contest)
    if link_day != day:
        raise PageError(f"overview row date {day} does not match its link date {link_day}")
    for other in (daily, task_link):
        if other is not None and _task_identity(other, contest)[1:] != (number, day):
            raise PageError(f"overview row for {day} has links to different tasks")
    cancelled = len(cells) > 1 and "cancelled" in (cells[1].get("class") or [])
    return OverviewEntry(
        contest.slug, class_slug, name, day, number, False, cancelled, daily, task_link
    )


# --- pilots --------------------------------------------------------------------------------------


def _parse_pilots(soup: BeautifulSoup, contest: Contest) -> list[PilotEntry]:
    table = soup.select_one("table.pilot")
    if table is None:  # checked by the caller
        raise PageError("no pilots table")
    headers = [_text(th) for th in table.select("thead th")]
    needed = ["CN", "Contestant", "Club", "Glider", "Class", "Handicap"]
    if headers[: len(needed)] != needed:
        raise PageError(f"pilots table has unexpected columns {headers}")
    pilots = []
    for row in table.select("tbody tr"):
        cells = row.find_all("td")
        if len(cells) < len(needed):
            raise PageError("a row in the pilots table has fewer cells than the header")
        cn, pilot, club, glider, cls, handicap = (_text(td) for td in cells[: len(needed)])
        pilots.append(PilotEntry(contest.slug, cls, cn, pilot, club, glider, handicap))
    if not pilots:
        raise PageError("the pilots table has no rows (maybe saved before it finished loading)")
    return pilots


# --- task page -----------------------------------------------------------------------------------


def _task_json(html: str) -> dict[str, object]:
    marker = html.find("taskNormalize(")
    if marker < 0:
        raise PageError("the Task page has no task data (turnpoint coordinates)")
    start = html.find("{", marker)
    try:
        data, _ = json.JSONDecoder().raw_decode(html[start:])
    except json.JSONDecodeError as error:
        raise PageError(f"the task data on the Task page is unreadable ({error.msg})") from error
    if not isinstance(data, dict):
        raise PageError("the task data on the Task page has an unexpected shape")
    return data


def _parse_task(soup: BeautifulSoup, html: str, contest: Contest) -> TaskDetail:
    path = _active_tab_path(soup)
    class_slug, number, day = _task_identity(path, contest)
    data = _task_json(html)
    zones = []
    for row in soup.select("table.task tbody tr"):
        cells = row.find_all("td")
        if not cells:
            raise PageError("an empty row in the task table")
        zones.append(_text(cells[-1]))
    raw_points = data.get("task_points")
    if not isinstance(raw_points, list) or not raw_points:
        raise PageError("the task data has no turnpoints")
    points = []
    for index, raw in enumerate(raw_points):
        if not isinstance(raw, dict):
            raise PageError("a turnpoint in the task data has an unexpected shape")
        try:
            lat = math.degrees(float(raw["latitude"]))
            lon = math.degrees(float(raw["longitude"]))
        except (KeyError, TypeError, ValueError) as error:
            raise PageError("a turnpoint in the task data has no valid coordinates") from error
        if not (
            math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
        ):
            raise PageError("a turnpoint in the task data has impossible coordinates")
        elevation = raw.get("elevation")
        points.append(
            TaskPoint(
                name=str(raw.get("name", "")),
                lat_deg=lat,
                lon_deg=lon,
                elevation_m=float(elevation)
                if isinstance(elevation, int | float) and math.isfinite(elevation)
                else None,
                point_type=str(raw.get("type", "")),
                zone=zones[index] if index < len(zones) else "",
            )
        )
    notes_node = soup.select_one("h3 + p")
    notes_text = notes_node.get_text("\n") if notes_node is not None else ""
    notes = tuple(line.strip() for line in notes_text.splitlines() if line.strip())
    qnh = data.get("qnh")
    no_start = data.get("no_start")
    return TaskDetail(
        contest_slug=contest.slug,
        class_slug=class_slug,
        task_number=number,
        day=day,
        task_path=path,
        qnh_hpa=int(qnh) if isinstance(qnh, int | float) and math.isfinite(qnh) and qnh else None,
        no_start_before=str(no_start) if no_start else None,
        notes=notes,
        inactive_airspaces=_text(soup.select_one("div.task-excluded-airspaces strong")) or None,
        points=tuple(points),
    )
