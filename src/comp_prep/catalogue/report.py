"""Plain-language summary for the console and a local checklist page of what is still missing.

Neither output contains pilot names: flights are identified by competition number (CN), glider
and class only.
"""

from __future__ import annotations

import html
from collections import Counter
from pathlib import Path

from comp_prep.catalogue.builder import Catalogue, GliderFilter, MissingReport, flight_span

SOARINGSPOT = "https://www.soaringspot.com"


def summary_lines(
    catalogue: Catalogue, glider_filter: GliderFilter, missing: MissingReport
) -> list[str]:
    lines = ["Catalogue summary"]
    if glider_filter.wingspan_m is not None:
        lines.append(f"  (flights limited to {glider_filter.wingspan_m:g} m gliders)")
    lines.append(f"  Competitions: {len(catalogue.contests)}")
    days_by_contest: Counter[str] = Counter()
    cancelled_by_contest: Counter[str] = Counter()
    for day in catalogue.task_days.values():
        (cancelled_by_contest if day.cancelled else days_by_contest)[day.contest_slug] += 1
    flights_by_contest_class: Counter[tuple[str, str]] = Counter()
    unique_by_contest: Counter[str] = Counter()
    for key, results in catalogue.flights().items():
        if glider_filter.accepts(flight_span(catalogue, results)[0]) is not True:
            continue
        unique_by_contest[key.contest_slug] += 1
        for result in results:
            flights_by_contest_class[(key.contest_slug, result.class_slug)] += 1
    for slug, contest in sorted(catalogue.contests.items()):
        classes = sorted(
            {e.class_slug for e in catalogue.overview.values() if e.contest_slug == slug}
        )
        lines.append(
            f"  {contest.name} {contest.year or ''}: {len(classes)} classes, "
            f"{days_by_contest[slug] + cancelled_by_contest[slug]} class-days with saved results "
            f"({cancelled_by_contest[slug]} of them cancelled), {unique_by_contest[slug]} flights"
        )
        for line in _class_lines(catalogue, slug, flights_by_contest_class):
            lines.append(line)
    lines.append(f"  Flight logs matched: {len(catalogue.igc_matches)}")
    lines.append(
        f"  Still missing: {len(missing.daily_pages)} daily results pages, "
        f"{len(missing.task_pages)} task pages, {len(missing.flight_logs)} flight logs "
        "(daily pages only for classes you have started)"
    )
    for slug, classes in sorted(missing.not_started.items()):
        contest = catalogue.contests.get(slug)
        label = f"{contest.name} {contest.year or ''}".strip() if contest else slug
        lines.append(f"  Classes not started in {label}: {', '.join(classes)}")
    if missing.unknown_gliders:
        lines.append(
            "  Gliders whose wingspan cannot be told from the name (not counted, please "
            "classify): " + ", ".join(sorted(missing.unknown_gliders))
        )
    cn_notes = sum(any("competition number" in n for n in m.notes) for m in catalogue.igc_matches)
    glider_notes = sum(any("glider name" in n for n in m.notes) for m in catalogue.igc_matches)
    if cn_notes or glider_notes:
        lines.append(
            f"  Flight logs whose logger shows a different competition number: {cn_notes}, "
            f"glider name: {glider_notes} (normal, loggers are set up by pilots; matched by "
            "SoaringSpot's file name; details in the database)"
        )
    warnings = [m for m in catalogue.igc_matches if m.warning]
    if warnings:
        lines.append("  Flight logs not used for results (kept for later analysis):")
        lines += [f"    - {m.file}: {m.warning}" for m in warnings]
    if catalogue.notices:
        lines.append("  Files not used:")
        lines += [f"    - {n.file}: {n.message}" for n in catalogue.notices]
    if catalogue.problems:
        lines.append(f"  SKIPPED {len(catalogue.problems)} file(s) - please check:")
        lines += [f"    - {p.file}: {p.reason}" for p in catalogue.problems]
    return lines


def _class_lines(
    catalogue: Catalogue, slug: str, results_by_class: Counter[tuple[str, str]]
) -> list[str]:
    """Per class: task days from the overview (flown / cancelled / no task), daily pages saved
    and results counted."""
    names: dict[str, str] = {}
    flown: Counter[str] = Counter()
    cancelled: Counter[str] = Counter()
    no_task: Counter[str] = Counter()
    practice: Counter[str] = Counter()
    for entry in catalogue.overview.values():
        if entry.contest_slug != slug:
            continue
        names[entry.class_slug] = entry.class_name
        if entry.no_task:
            no_task[entry.class_slug] += 1
        elif entry.task_number is not None and entry.task_number < 0:
            practice[entry.class_slug] += 1
        elif entry.task_number is not None and catalogue.is_cancelled(
            slug, entry.class_slug, entry.task_number
        ):
            cancelled[entry.class_slug] += 1
        else:
            flown[entry.class_slug] += 1
    saved: Counter[str] = Counter()
    for day in catalogue.task_days.values():
        if day.contest_slug == slug:
            names.setdefault(day.class_slug, day.class_name)
            saved[day.class_slug] += 1
    lines = []
    for class_slug in sorted(names):
        overview = (
            f"{flown[class_slug]} task days, {cancelled[class_slug]} cancelled, "
            f"{no_task[class_slug]} without task"
            + (f", {practice[class_slug]} practice" if practice[class_slug] else "")
            + "; "
            if class_slug in flown or class_slug in cancelled or class_slug in no_task
            else "overview page not saved; "
        )
        lines.append(
            f"      {names[class_slug]}: {overview}{saved[class_slug]} daily pages saved, "
            f"{results_by_class[(slug, class_slug)]} results counted"
        )
    return lines


def _task_label(number: int | None) -> str:
    if number is None:
        return "no task"
    return f"practice {-number}" if number < 0 else f"task {number}"


def _link(path: str, label: str, suffix: str = "") -> str:
    if not path.startswith("/") or path.startswith("//") or any(c in path for c in "@\\ \t\n"):
        raise ValueError("refusing to build a link that would not point to SoaringSpot")
    url = html.escape(SOARINGSPOT + path + suffix, quote=True)
    return f'<a href="{url}" target="_blank" rel="noopener">{html.escape(label)}</a>'


def write_missing_page(
    catalogue: Catalogue, missing: MissingReport, path: Path, glider_filter: GliderFilter
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    names = {slug: f"{c.name} {c.year or ''}".strip() for slug, c in catalogue.contests.items()}
    parts = [
        "<!DOCTYPE html>",
        '<html lang="en"><head><meta charset="utf-8">',
        "<title>Rieti catalogue: still to save</title>",
        "<style>body{font-family:system-ui,sans-serif;max-width:60rem;margin:2rem auto;"
        "padding:0 1rem;line-height:1.5;color:#111}h2{margin-top:2rem}"
        "li{margin:.15rem 0}a{color:#0645ad}</style></head><body>",
        "<h1>Still to save</h1>",
        "<p>Open each link, then save the page (or download the flight log) into the matching "
        "folder under <code>data/inbox/</code>. Run <code>comp-prep catalogue</code> again to "
        "update this list.</p>",
    ]
    if glider_filter.wingspan_m is not None:
        parts.append(f"<p>Flight logs are limited to {glider_filter.wingspan_m:g} m gliders.</p>")
    parts.append(
        f"<h2>Daily results pages ({len(missing.daily_pages)})</h2>"
        "<p>Only for classes where at least one daily page is saved. To start another class, "
        "save one of its daily pages and run the command again.</p>"
    )
    for slug, classes in sorted(missing.not_started.items()):
        parts.append(
            f"<p>Not started in {html.escape(names.get(slug, slug))}: "
            f"{html.escape(', '.join(classes))}</p>"
        )
    parts.append("<ul>")
    for entry in missing.daily_pages:
        if entry.daily_path is None:  # filtered by missing_report
            continue
        label = (
            f"{names.get(entry.contest_slug, entry.contest_slug)} · {entry.class_name} · "
            f"{_task_label(entry.task_number)} · {entry.day:%d %b %Y}"
        )
        parts.append(f"<li>{_link(entry.daily_path, label)} → pages/</li>")
    parts.append("</ul>")
    parts.append(
        f"<h2>Task pages ({len(missing.task_pages)})</h2>"
        "<p>One Task page per distinct task is enough. Tasks appear here once their daily "
        "results page is saved, because only then is it clear which classes shared a task.</p><ul>"
    )
    for entry in missing.task_pages:
        if entry.task_path is None:  # filtered by missing_report
            continue
        label = (
            f"{names.get(entry.contest_slug, entry.contest_slug)} · {entry.class_name} · "
            f"{_task_label(entry.task_number)} · {entry.day:%d %b %Y}"
        )
        parts.append(f"<li>{_link(entry.task_path, label)} → pages/</li>")
    parts.append("</ul>")
    parts.append(f"<h2>Flight logs ({len(missing.flight_logs)})</h2><ul>")
    for key, result in missing.flight_logs:
        if result.igc_path is None:  # filtered by missing_report
            continue
        label = (
            f"{names.get(key.contest_slug, key.contest_slug)} · {key.day:%d %b %Y} · "
            f"{key.cn} · {result.glider}"
        )
        parts.append(f"<li>{_link(result.igc_path, label, '?dl=1')} → igc/</li>")
    parts.append("</ul></body></html>")
    path.write_text("\n".join(parts), encoding="utf-8")
