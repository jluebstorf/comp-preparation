"""Console summary and the SeeYou comparison page. No pilot names: flights are named by their
SoaringSpot file name (date code + competition number)."""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from comp_prep.flights.daystats import DayClimbTops, DayWind, compass
from comp_prep.flights.processing import FlightResultSummary, ProcessingRun


def _fmt(value: float | None, digits: int = 1) -> str:
    return "-" if value is None else f"{value:.{digits}f}"


def summary_lines(run: ProcessingRun, winds: list[DayWind], tops: list[DayClimbTops]) -> list[str]:
    lines = ["Flight processing summary", f"  Flights processed: {len(run.flights)}"]
    uncertain = [f for f in run.flights if f.altitude.uncertain]
    engines = [f for f in run.flights if f.phases.engine_runs]
    lines.append(
        f"  Climbs: {sum(len(f.phases.climbs) for f in run.flights)}, "
        f"glides: {sum(len(f.phases.glides) for f in run.flights)}"
    )
    lines.append(f"  Altitude uncertain: {len(uncertain)}; engine sensor active: {len(engines)}")
    for f in uncertain:
        lines.append(f"    - {f.file}: {'; '.join(f.altitude.reasons)}")
    offsets = [f.warm_air_offset_m for f in run.flights if f.warm_air_offset_m is not None]
    if offsets:
        offsets.sort()
        lines.append(
            f"  GPS minus instrument altitude at climb tops (warm air): median "
            f"{offsets[len(offsets) // 2]:+.0f} m"
        )
    days = Counter(f.key.day for f in run.flights)
    for day in sorted(days):
        day_tops = [t for t in tops if t.day == day]
        best = max(day_tops, key=lambda t: t.median_top_m, default=None)
        lines.append(f"  {day}: {days[day]} flights")
        if best is not None:
            lines.append(
                f"      highest climb tops (lower bound for cloudbase): median "
                f"{best.median_top_m:.0f} m, top 10 % {best.top10_m:.0f} m "
                f"({best.window_start_local_h:02d}-{best.window_start_local_h + 2:02d} h, "
                f"{best.n_climbs} climbs)"
            )
        for w in (w for w in winds if w.day == day):
            flags = ", ".join(x for x, on in (("weak", w.weak), ("variable", w.variable)) if on)
            lines.append(
                f"      wind {w.band_low_m}-{w.band_low_m + 500} m, "
                f"{w.window_start_local_h:02d}-{w.window_start_local_h + 2:02d} h: "
                f"{compass(w.wind_from_deg)} {w.wind_kmh:.0f} km/h ({w.n_climbs} climbs"
                + (f", {flags}" if flags else "")
                + ")"
            )
    if run.problems:
        lines.append(f"  SKIPPED {len(run.problems)} flight log(s):")
        lines += [f"    - {file}: {reason}" for file, reason in run.problems]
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
        "#999;padding:.3rem .6rem;text-align:right}th:first-child,td:first-child{text-align:left}"
        "input{width:6rem}</style></head><body><h1>Check against SeeYou</h1>",
        "<p>Open the same flight in SeeYou and type its values into the empty boxes. Expected "
        "agreement: average climb within 0.3 m/s, time circling within 5 percentage points. "
        "Note: tools differ a little in where a climb starts and ends.</p>",
    ]
    for f in flights:
        parts.append(
            f"<h2>{html.escape(f.file)} ({f.key.day})</h2><table>"
            "<tr><th>Value</th><th>This tool</th><th>SeeYou</th></tr>"
        )
        for label, value in rows:
            parts.append(
                f"<tr><td>{html.escape(label)}</td><td>{html.escape(value(f))}</td>"
                "<td><input></td></tr>"
            )
        parts.append("</table>")
    parts.append("</body></html>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")
