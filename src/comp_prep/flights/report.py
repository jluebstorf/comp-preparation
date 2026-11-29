"""Console summary and the SeeYou comparison page. No pilot names: flights are named by their
SoaringSpot file name (date code + competition number)."""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from comp_prep.flights.daystats import DayClimbTops, DayWind, compass, local_hour
from comp_prep.flights.processing import FlightResultSummary, ProcessingRun


def _fmt(value: float | None, digits: int = 1) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def _clock(t_utc_s: float) -> str:
    minutes = round(local_hour(t_utc_s) * 60) % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def summary_lines(run: ProcessingRun, winds: list[DayWind], tops: list[DayClimbTops]) -> list[str]:
    lines = ["Flight processing summary", f"  Flights processed: {len(run.flights)}"]
    climbs = [c for f in run.flights for c in f.phases.climbs]
    glides = sum(len(f.phases.glides) for f in run.flights)
    lines.append(f"  Climbs: {len(climbs)}, glides: {glides}")
    with_wind = sum(1 for c in climbs if c.wind_kmh is not None)
    lines.append(f"  Wind measured in {with_wind} of {len(climbs)} climbs")
    engines = [f for f in run.flights if f.phases.engine_runs]
    lines.append(f"  Engine sensor active: {len(engines)} flight(s)")
    for f in engines:
        spans = ", ".join(
            f"{_clock(e.start_s)} at {e.alt_start_m:.0f} m" for e in f.phases.engine_runs
        )
        lines.append(f"    - {f.file}: {spans}")
    excluded = run.excluded_from_day_values()
    lines.append(f"  Left out of day values (problems): {len(excluded)} flight(s)")
    for f in excluded:
        lines.append(f"    - {f.file}: {'; '.join(f.problems)}")
    offsets = sorted(f.warm_air_offset_m for f in run.flights if f.warm_air_offset_m is not None)
    if offsets:
        lines.append(
            f"  GPS minus instrument altitude at climb tops (warm air): median "
            f"{offsets[len(offsets) // 2]:+.0f} m"
        )
    days = Counter(f.key.day for f in run.flights)
    for day in sorted(days):
        lines += _day_lines(day, days[day], winds, tops)
    if run.problems:
        lines.append(f"  SKIPPED {len(run.problems)} flight log(s):")
        lines += [f"    - {file}: {reason}" for file, reason in run.problems]
    return lines


def _day_lines(day: object, n: int, winds: list[DayWind], tops: list[DayClimbTops]) -> list[str]:
    lines = [f"  {day}: {n} flights"]
    best = max((t for t in tops if t.day == day), key=lambda t: t.median_top_m, default=None)
    if best is not None:
        lines.append(
            f"      highest climb tops (lower bound for cloudbase): median "
            f"{best.median_top_m:.0f} m, top 10 % {best.top10_m:.0f} m "
            f"({best.window_start_local_h:02d}-{best.window_start_local_h + 2:02d} h, "
            f"{best.n_climbs} climbs from {best.n_flights} flights"
            + (", weak" if best.weak else "")
            + ")"
        )
    for w in (w for w in winds if w.day == day):
        flags = ", ".join(x for x, on in (("weak", w.weak), ("variable", w.variable)) if on)
        lines.append(
            f"      wind {w.band_low_m}-{w.band_low_m + 500} m, "
            f"{w.window_start_local_h:02d}-{w.window_start_local_h + 2:02d} h: "
            f"{compass(w.wind_from_deg)} {w.wind_kmh:.0f} km/h ({w.n_climbs} climbs, "
            f"{w.n_flights} flights" + (f", {flags}" if flags else "") + ")"
        )
    return lines


def write_compare_page(flights: list[FlightResultSummary], path: Path) -> None:
    rows: list[tuple[str, Callable[[FlightResultSummary], str]]] = [
        ("Number of climbs", lambda f: str(len(f.phases.climbs))),
        ("Average climb (m/s)", lambda f: _fmt(f.avg_climb_mps, 2)),
        ("Time circling (%)", lambda f: _fmt(f.circling_pct)),
        ("Average glide ratio", lambda f: _fmt(f.avg_glide_ratio)),
        ("Average cruise speed (km/h)", lambda f: _fmt(f.cruise_kmh)),
        ("Highest altitude (m, QNH)", lambda f: _fmt(f.max_alt_m, 0)),
    ]
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        "<title>Check against SeeYou</title><style>body{font-family:system-ui,sans-serif;"
        "margin:2rem}table{border-collapse:collapse;margin-bottom:2rem}td,th{border:1px solid "
        "#999;padding:.3rem .6rem;text-align:right}th[scope=row],caption{text-align:left}"
        "input{width:6rem}</style></head><body><h1>Check against SeeYou</h1>",
        "<p>Open the same flight in SeeYou and type its values into the empty boxes. Expected "
        "agreement: average climb within 0.3 m/s, time circling within 5 percentage points. "
        "Note: tools differ a little in where a climb starts and ends, and this tool also counts "
        "circles in sink as climbs.</p>",
    ]
    for f in flights:
        caption = f"{html.escape(f.file)} ({f.key.day})"
        parts.append(
            f"<h2>{caption}</h2><table><caption>Values for {caption}</caption>"
            '<tr><th scope="col">Value</th><th scope="col">This tool</th>'
            '<th scope="col">SeeYou</th></tr>'
        )
        if f.problems:
            parts.append(
                f'<tr><td colspan="3">Note: {html.escape("; ".join(f.problems))}</td></tr>'
            )
        for label, value in rows:
            parts.append(
                f'<tr><th scope="row">{html.escape(label)}</th><td>{html.escape(value(f))}</td>'
                f'<td><input aria-label="SeeYou: {html.escape(label, quote=True)}"></td></tr>'
            )
        parts.append("</table>")
    parts.append("</body></html>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")
