"""Console summary and the suspicious-field list (HTML + CSV) for ``comp-prep geo``."""

from __future__ import annotations

import csv
import html
import io
from collections import Counter
from pathlib import Path

from comp_prep.geo.checked_list import GONE, Entry, MergeResult
from comp_prep.geo.checks import BLOCKING, SEVERITY, CheckedPoint
from comp_prep.geo.cup import ORGANISERS
from comp_prep.geo.openair import AirspaceFile
from comp_prep.geo.ratings import COLOUR, Matched, Ratings
from comp_prep.geo.terrain import ATTRIBUTION, TerrainLoad

_HEADER = ("worst finding", "name", "code", "type", "stated elevation m", "terrain m",
           "findings", "checked by PO", "rating", "source", "line in source file")  # fmt: skip
RATINGS_NOTICE = (
    "Field ratings: streckenflug.at Landewiesen catalogue, private use only (not to be copied or "
    "passed on). Ratings do not replace your own inspection of a field."
)


def suspicious(points: list[CheckedPoint]) -> list[CheckedPoint]:
    """Points with at least one finding: landable fields first, then turnpoints; worst first."""
    found = [p for p in points if p.findings]
    return sorted(found, key=lambda p: (not p.waypoint.landable, p.worst, p.waypoint.name.lower()))


def _num(value: float | None) -> str:
    return "" if value is None else f"{value:.0f}"


def _rows(points: list[CheckedPoint], checked: dict[tuple[str, str], Entry]) -> list[list[str]]:
    rows = []
    for p in suspicious(points):
        wp = p.waypoint
        entry = checked.get((wp.name, wp.code)) if wp.landable and wp.source == ORGANISERS else None
        rating = p.rating
        rows.append(
            [
                SEVERITY[p.worst],
                wp.name,
                wp.code,
                wp.kind,
                _num(wp.elevation_m),
                _num(p.terrain_m),
                "; ".join(f"{f.kind}: {f.reason}" for f in p.findings),
                entry.checked if entry else "",
                f"Kat {rating.category} {rating.year} ({rating.colour})" if rating else "",
                wp.source,
                str(wp.line),
            ]
        )
    return rows


def write_suspicious(
    points: list[CheckedPoint], checked: list[Entry], html_path: Path, csv_path: Path
) -> None:
    by_key = {e.key: e for e in checked}
    rows = _rows(points, by_key)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(_HEADER)
    writer.writerows(rows)
    csv_path.write_bytes(out.getvalue().encode("utf-8-sig"))

    blocking = ", ".join(sorted(BLOCKING))
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        "<title>Suspicious fields and turnpoints</title><style>body{font-family:system-ui,"
        "sans-serif;margin:2rem}table{border-collapse:collapse}td,th{border:1px solid #999;"
        "padding:.3rem .6rem;text-align:left;vertical-align:top}</style></head><body>",
        "<h1>Suspicious fields and turnpoints</h1>",
        f"<p>{len(rows)} of {len(points)} points have a finding, "
        "worst first. The organisers' data is not changed; check these by hand and write what "
        "you find in the notes column of <code>landables/checked.csv</code>. Fields with "
        f"<strong>{html.escape(blocking)}</strong> are never used for safety heights, even when "
        "checked.</p>",
        "<table><caption>Points with findings</caption><tr>",
        *[f'<th scope="col">{html.escape(h)}</th>' for h in _HEADER],
        "</tr>",
    ]
    for row in rows:
        parts.append("<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>")
    parts += [
        "</table>",
        f"<p><small>{html.escape(ATTRIBUTION)}</small></p>",
        f"<p><small>{html.escape(RATINGS_NOTICE)}</small></p></body></html>",
    ]
    html_path.write_text("\n".join(parts), encoding="utf-8")


def summary_lines(
    *,
    terrain: TerrainLoad,
    airspace: AirspaceFile,
    airspace_name: str,
    points: list[CheckedPoint],
    waypoint_problems: list[tuple[int, str]],
    merge: MergeResult,
) -> list[str]:
    lines = ["Terrain, airspace and landables summary"]
    lines.append(
        f"  Terrain tiles: {len(terrain.loaded)} loaded ({len(terrain.downloaded)} downloaded "
        f"now), {len(terrain.sea)} open sea, {len(terrain.failed)} FAILED"
    )
    if terrain.list_problem:
        lines.append(f"    tile list: {terrain.list_problem}")
    lines += [f"    - {name}: {reason}" for name, reason in sorted(terrain.failed.items())]
    lines.append(
        f"  Airspace ({airspace_name}): {len(airspace.zones)} zones loaded, "
        f"{len(airspace.problems)} could not be read"
    )
    lines += [f"    - line {n}: {reason}" for n, reason in airspace.problems]
    unstated = [z.name for z in airspace.zones if "unstated" in (_ref(z.floor), _ref(z.ceiling))]
    if unstated:
        lines.append(
            "    note: height without AMSL/AGL in the file (kept as written): "
            + ", ".join(unstated)
        )
    kinds = Counter(p.waypoint.kind for p in points)
    lines.append(
        f"  Points: {len(points)} ("
        + ", ".join(f"{n} {kind}" for kind, n in sorted(kinds.items()))
        + ")"
    )
    if waypoint_problems:
        lines.append(f"  {len(waypoint_problems)} line(s) of the waypoint file could not be read:")
        lines += [f"    - line {n}: {reason}" for n, reason in waypoint_problems]
    current = [e for e in merge.entries if e.status != GONE]
    states = Counter(e.checked for e in current)
    lines.append(
        f"  Landable fields: {len(current)} — checked {states['yes']}, not checked "
        f"{states['no']}, re-check {states['re-check']}"
    )
    if merge.added:
        lines.append(f"    new in the checked list: {len(merge.added)}")
    lines += [f"    RE-CHECK {name}: {reason}" for name, reason in merge.rechecks]
    if merge.gone:
        lines.append(f"    no longer in the organisers' file: {', '.join(merge.gone)}")
    for label, landable in (("landable fields", True), ("turnpoints", False)):
        found = Counter(k for p in points if p.waypoint.landable == landable for k in set(p.kinds))
        counts = ", ".join(f"{kind} {found[kind]}" for kind in SEVERITY if found[kind])
        lines.append(f"  Findings on {label}: {counts or 'none'}")
    return lines


def _ref(level: object) -> str:
    return str(getattr(level, "reference", ""))


def rating_lines(
    path: Path | None, rated: Ratings, matched: Matched, usable: dict[str, int] | None
) -> list[str]:
    """Summary of the streckenflug.at ratings and of the fields usable for safety (AC9-AC11)."""
    if path is None:
        lines = [
            "  No streckenflug.at catalogue found (data/inbox/streckenflug-*/): only fields you "
            "checked can be used."
        ]
    else:
        categories = Counter(r.category for r in rated.ratings)
        added = sum(1 for wp in matched.waypoints if wp.source != ORGANISERS)
        lines = [
            f"  Ratings ({path.name}): {len(rated.ratings)} fields — "
            + ", ".join(f"Kat {c} ({COLOUR[c]}) {categories[c]}" for c in sorted(COLOUR))
            + f"; {len(rated.ratings) - added} matched organisers' fields, {added} added as "
            "fields of their own"
        ]
        if rated.problems:
            lines.append(f"    {len(rated.problems)} catalogue line(s) could not be used:")
            lines += [f"    - line {n}: {reason}" for n, reason in rated.problems]
    if usable is None:
        lines.append("  Usable for safety heights: UNKNOWN (see the message above)")
        return lines
    total = sum(usable.values())
    detail = ", ".join(f"{k} {v}" for k, v in sorted(usable.items()))
    lines.append(f"  Usable for safety heights: {total}" + (f" ({detail})" if detail else ""))
    return lines
