"""The maps as Google Earth layers (KML) and CSV tables (spec 005, AC7).

No pilot names, competition numbers or flight ids are written: only counts, days, positions and
heights. The files stay under ``data/`` (other pilots' flights, ADR-0007).
"""

from __future__ import annotations

import csv
import html
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from comp_prep.geo.geometry import bearing_deg, destination, distance_m
from comp_prep.geo.safety import SafeLandable
from comp_prep.routes.flight import AIRFIELD_LANDING, ENGINE_SAVE, LOW_SAVE, OUTLANDING, Event
from comp_prep.routes.grid import Grid
from comp_prep.routes.hops import Point
from comp_prep.routes.maps import Cluster, ThermalSquare, TrafficSquare, danger_group
from comp_prep.routes.network import Area
from comp_prep.routes.routeview import Observed, RouteView

# KML colours are aabbggrr.
# Traffic: see-through yellow -> red bands (PO, 2026-11-30: the corridors must stand out).
TRAFFIC_BINS = [(200, "900000ff", "200 or more"), (100, "800045ff", "100-199"),
                (50, "7000a5ff", "50-99"), (0, "6000d7ff", "fewer than 50")]  # fmt: skip
# Thermals: dots, light blue (weak climb) -> purple (strong), never the traffic colours.
THERMAL_BINS = [(2.5, "ff800080", "2.5 m/s or more"), (2.0, "ffd30094", "2.0-2.5 m/s"),
                (1.5, "ffe22b8a", "1.5-2.0 m/s"), (1.0, "ffe16941", "1.0-1.5 m/s"),
                (-99.0, "ffface87", "below 1.0 m/s")]  # fmt: skip
QUIET_COLOUR = "40ffffff"  # faint white: routes flown by fewer pilots
ROUTE_COLOUR = "ffffff00"  # cyan
TRAP_COLOUR = "ff0045ff"  # orange-red
ROUTE_WIDTH = 2  # thin lines: in shared corridors the labels, not the lines, carry the numbers
PNR_ICON = "http://maps.google.com/mapfiles/kml/shapes/forbidden.png"
FIELD_ICON = "http://maps.google.com/mapfiles/kml/shapes/flag.png"
FIELD_COLOURS = {
    "green": "ff00c000",
    "yellow": "ff00ffff",
    "red": "ff0000ff",
    "checked": "ffffffff",
}
DOT_ICON = "http://maps.google.com/mapfiles/kml/shapes/shaded_dot.png"
DANGER_STYLE = {
    OUTLANDING: ("ff0000ff", "http://maps.google.com/mapfiles/kml/shapes/caution.png"),
    ENGINE_SAVE: ("ff00a5ff", "http://maps.google.com/mapfiles/kml/shapes/caution.png"),
    AIRFIELD_LANDING: ("ffff8000", "http://maps.google.com/mapfiles/kml/shapes/airports.png"),
    LOW_SAVE: ("ff00ffff", "http://maps.google.com/mapfiles/kml/shapes/triangle.png"),
}
SHORT_KIND = {OUTLANDING: "outl.", AIRFIELD_LANDING: "airf.", LOW_SAVE: "low"}
ARROW_ICON = "http://maps.google.com/mapfiles/kml/shapes/arrow.png"  # points north at heading 0
ARROW_SCALE = 0.6
ARROW_MERGE_M = 1500.0  # lines ending this close, flown the same way, share one arrow (B-044)
ARROW_MERGE_DEG = 45.0
# Area labels are moved off danger symbols (PO screenshot, 2026-11-30): a label stays at the area
# centre unless a danger symbol is within LABEL_CLEAR_M of it; then it moves up to LABEL_MOVE_M in
# one of eight directions. Only the point is kept clear: Google Earth writes the text left, right
# or centred on it, depending on what else is on the screen.
LABEL_CLEAR_M = 2500.0  # the big danger symbols are about 3 km wide when the whole area shows
LABEL_MOVE_M = (2000.0, 4000.0)
LAYER_NAMES = {
    OUTLANDING: "Danger: outlandings (field landings and engine saves)",
    AIRFIELD_LANDING: "Danger: landed at another airfield",
    LOW_SAVE: "Danger: low saves",
}


@dataclass(frozen=True)
class Maps:
    traffic: list[TrafficSquare]
    thermals: list[ThermalSquare]
    thermals_before_start: list[ThermalSquare]
    clusters: list[Cluster]
    single_events: list[Event]
    notes: list[str] = field(default_factory=list)  # what was analysed and left out
    routes: list[RouteView] = field(default_factory=list)
    assumptions: str = ""  # the safety assumptions behind every commit height
    route_map_min: int = 10  # routes with this many flights are on the map by default


def _hours(h: float) -> str:
    minutes = round(h * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _polygon(
    grid: Grid,
    square_cell: tuple[int, int],
    name: str,
    desc: str,
    style: str,
    *,
    visible: bool = True,
) -> str:
    ring = grid.corners(square_cell)
    coords = " ".join(f"{lon:.6f},{lat:.6f},0" for lat, lon in [*ring, ring[0]])
    return (
        f"<Placemark><name>{html.escape(name)}</name><visibility>{int(visible)}</visibility>"
        f"<description>{html.escape(desc)}</description><styleUrl>#{style}</styleUrl>"
        "<Polygon><tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode>"
        f"<outerBoundaryIs><LinearRing><coordinates>{coords}</coordinates></LinearRing>"
        "</outerBoundaryIs></Polygon></Placemark>"
    )


def _point(
    lat: float, lon: float, name: str, desc: str, style: str, *, visible: bool = True
) -> str:
    return (
        f"<Placemark><name>{html.escape(name)}</name><visibility>{int(visible)}</visibility>"
        f"<description>{html.escape(desc)}</description><styleUrl>#{style}</styleUrl>"
        f"<Point><coordinates>{lon:.6f},{lat:.6f},0</coordinates></Point></Placemark>"
    )


def _folder(name: str, items: list[str], visible: bool = True) -> str:
    return (f"<Folder><name>{html.escape(name)}</name><visibility>{int(visible)}</visibility>"
            + "".join(items) + "</Folder>")  # fmt: skip


def _styles() -> str:
    out = []
    for i, (_, colour, _) in enumerate(TRAFFIC_BINS):
        out.append(f'<Style id="traffic{i}"><LineStyle><width>0</width></LineStyle>'
                   f"<PolyStyle><color>{colour}</color></PolyStyle></Style>")  # fmt: skip
    out.append(
        '<Style id="quiet"><LineStyle><width>0</width></LineStyle>'
        f"<PolyStyle><color>{QUIET_COLOUR}</color></PolyStyle></Style>"
    )
    for i, (_, colour, _) in enumerate(THERMAL_BINS):
        out.append(f'<Style id="thermal{i}"><IconStyle><color>{colour}</color><scale>0.9</scale>'
                   f"<Icon><href>{DOT_ICON}</href></Icon></IconStyle>"
                   "<LabelStyle><scale>0</scale></LabelStyle></Style>")  # fmt: skip
    for kind, (colour, icon) in DANGER_STYLE.items():
        key = kind.replace(" ", "_")
        for size, scale in (("big", 1.5), ("small", 0.8)):
            out.append(f'<Style id="{key}_{size}"><IconStyle><color>{colour}</color>'
                       f"<scale>{scale}</scale><Icon><href>{icon}</href></Icon></IconStyle>"
                       f"<LabelStyle><scale>{0.9 if size == 'big' else 0}</scale></LabelStyle>"
                       "</Style>")  # fmt: skip
    for key, colour in (("route", ROUTE_COLOUR), ("route_trap", TRAP_COLOUR)):
        out.append(f'<Style id="{key}"><LineStyle><color>{colour}</color>'
                   f"<width>{ROUTE_WIDTH}</width></LineStyle></Style>")  # fmt: skip
        out.append(f'<Style id="{key}_label"><IconStyle><color>{colour}</color><scale>0.6</scale>'
                   f"<Icon><href>{DOT_ICON}</href></Icon></IconStyle>"
                   "<LabelStyle><scale>0.8</scale></LabelStyle></Style>")  # fmt: skip
    out.append('<Style id="pnr"><IconStyle><color>ffffffff</color><scale>0.7</scale>'
               f"<Icon><href>{PNR_ICON}</href></Icon></IconStyle>"
               "<LabelStyle><scale>0</scale></LabelStyle></Style>")  # fmt: skip
    for colour, kml_colour in FIELD_COLOURS.items():
        out.append(f'<Style id="field_{colour}"><IconStyle><color>{kml_colour}</color>'
                   f"<scale>0.8</scale><Icon><href>{FIELD_ICON}</href></Icon></IconStyle>"
                   "<LabelStyle><scale>0.6</scale></LabelStyle></Style>")  # fmt: skip
    return "".join(out)


# Icons on Google's server checked to exist (HTTP 200) on 2026-11-30; a missing one shows as a
# red X in Google Earth (arrow-down.png did).
KNOWN_ICONS = frozenset(
    f"http://maps.google.com/mapfiles/kml/shapes/{name}.png"
    for name in ("arrow", "caution", "airports", "forbidden", "shaded_dot", "flag", "triangle")
)


def unknown_icons(kml: str) -> set[str]:
    """Icon links in the file that are not on the checked list (should be empty)."""
    return set(re.findall(r"<href>([^<]+)</href>", kml)) - KNOWN_ICONS


def used_styles_are_defined(kml: str) -> set[str]:
    """Style names a placemark refers to that the file does not define (should be empty)."""
    used = set(re.findall(r"<styleUrl>#([^<]+)</styleUrl>", kml))
    return used - set(re.findall(r'<Style id="([^"]+)"', kml))


def _bin(value: float, bins: Sequence[tuple[float, str, str]]) -> int:
    return next(i for i, (low, _, _) in enumerate(bins) if value >= low)


def _thermal_items(grid: Grid, squares: list[ThermalSquare]) -> list[str]:
    """One dot per square, at its centre; hidden until the layer is switched on."""
    items = []
    for s in squares:
        style = f"thermal{_bin(s.median_climb_mps, THERMAL_BINS)}"
        top = "unknown" if s.median_top_m_msl is None else f"{s.median_top_m_msl:.0f} m"
        name = f"{s.median_climb_mps:.1f} m/s{' (weak)' if s.weak else ''}"
        desc = (f"{s.climbs} climbs by {s.flights} flights; median climb {s.median_climb_mps:.1f} "
                f"m/s; median top {top} (GPS); usual time {_hours(s.median_local_h)}"
                + ("; weak: fewer flights than the minimum" if s.weak else ""))  # fmt: skip
        items.append(_point(*grid.centre(s.cell), name, desc, style, visible=False))
    return items


def _danger_folders(maps: Maps) -> list[str]:
    folders = []
    for kind, layer in LAYER_NAMES.items():
        key = kind.replace(" ", "_")
        items = []
        for c in (c for c in maps.clusters if c.kind == kind):
            engine = sum(e.kind == ENGINE_SAVE for e in c.events)
            extra = f", {engine} of them engine saves" if engine else ""
            full = f"{len(c.events)} x {kind} ({c.days} day{'s' if c.days != 1 else ''}{extra})"
            name = f"{len(c.events)} {SHORT_KIND[kind]}"  # short on the map, full in the popup
            desc = full + ": " + "; ".join(f"{e.day} {e.kind}: {e.detail}" for e in c.events)
            items.append(_point(c.lat_deg, c.lon_deg, name, desc, f"{key}_big"))
        for e in (e for e in maps.single_events if danger_group(e.kind) == kind):
            style = f"{e.kind.replace(' ', '_')}_small"
            items.append(_point(e.lat_deg, e.lon_deg, e.kind, f"{e.day}: {e.detail}", style))
        folders.append(_folder(f"{layer} - {len(items)}", items))
    return folders


def write_kml(
    maps: Maps,
    grid: Grid,
    path: Path,
    *,
    traffic_min: int,
    thermal_min: int,
    quiet_min: int | None = None,
) -> None:
    """``traffic_min`` / ``thermal_min``: fewest flights for a square to be drawn on the map (the
    CSV tables list every square from ``min_flights_shown``)."""
    traffic = [
        _polygon(grid, s.cell, f"{s.flights} flights", f"{s.flights} flights glided through this "
                 f"square, {s.fast_flights} of them fast (fastest third of the day)",
                 f"traffic{_bin(s.flights, TRAFFIC_BINS)}")
        for s in maps.traffic if s.flights >= traffic_min
    ]  # fmt: skip
    low = traffic_min if quiet_min is None else quiet_min
    quiet = [
        _polygon(grid, s.cell, f"{s.flights} flights", f"{s.flights} flights glided through this "
                 f"square, {s.fast_flights} of them fast", "quiet", visible=False)
        for s in maps.traffic if low <= s.flights < traffic_min
    ]  # fmt: skip
    strong = [t for t in maps.thermals if t.flights >= thermal_min]
    few = [t for t in maps.thermals if t.flights < thermal_min]
    body = (
        _folder(f"Traffic: squares with {traffic_min} or more 15 m flights gliding (after the "
                "start)", traffic)
        + _folder(f"Traffic, quieter: {low}-{traffic_min - 1} flights", quiet, visible=False)
        + _folder(f"Thermals: {thermal_min} or more flights (climbs of 200 m or more, after the "
                  "start)", _thermal_items(grid, strong), visible=False)
        + _folder(f"Thermals: fewer than {thermal_min} flights", _thermal_items(grid, few),
                  visible=False)
        + _folder("Thermals before the start", _thermal_items(grid, maps.thermals_before_start),
                  visible=False)
        + "".join(_danger_folders(maps))
        + _route_folders(maps)
    )  # fmt: skip
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<kml xmlns="http://www.opengis.net/kml/2.2">'
        "<Document><name>Maps from the 15 m flights (comp-prep routes)</name>"
        "<description>"
        + html.escape(
            "Heights are GPS heights above sea level. Observed by other pilots: never a safety "
            "height. An empty area means no recorded event, not a safe area. "
            + " | ".join(maps.notes)
        )
        + "</description>"
        + _styles()
        + body
        + "</Document></kml>\n",
        encoding="utf-8",
    )


def write_csvs(maps: Maps, grid: Grid, out: Path) -> None:
    with (out / "traffic.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["square_lat", "square_lon", "flights", "fast_flights"])
        for s in maps.traffic:
            lat, lon = grid.centre(s.cell)
            w.writerow([f"{lat:.5f}", f"{lon:.5f}", s.flights, s.fast_flights])
    with (out / "thermals.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["layer", "square_lat", "square_lon", "climbs", "flights", "median_climb_mps",
                    "median_top_m_msl_gps", "usual_local_time", "weak"])  # fmt: skip
        for layer, squares in (("after start", maps.thermals),
                               ("before start", maps.thermals_before_start)):  # fmt: skip
            for t in squares:
                lat, lon = grid.centre(t.cell)
                top = "" if t.median_top_m_msl is None else f"{t.median_top_m_msl:.0f}"
                w.writerow([layer, f"{lat:.5f}", f"{lon:.5f}", t.climbs, t.flights,
                            f"{t.median_climb_mps:.2f}", top, _hours(t.median_local_h),
                            "yes" if t.weak else "no"])  # fmt: skip
    with (out / "danger.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["kind", "cluster", "cluster_events", "day", "lat", "lon",
                    "height_above_valley_floor_m", "detail"])  # fmt: skip
        rows = [(e.kind, f"C{n}", len(c.events), e) for n, c in enumerate(maps.clusters, 1)
                for e in c.events] + [(e.kind, "", 1, e) for e in maps.single_events]  # fmt: skip
        for kind, cluster, size, e in rows:
            height = "" if e.height_m is None else f"{e.height_m:.0f}"
            w.writerow([kind, cluster, size, e.day, f"{e.lat_deg:.5f}", f"{e.lon_deg:.5f}",
                        height, e.detail])  # fmt: skip


def _m(value: float | None) -> str:
    return "unknown" if value is None else f"{value:.0f} m"


def _obs(o: Observed) -> str:
    if o.median_m_msl is None:
        return f"too few flights with known heights ({o.flights})"
    return f"{o.median_m_msl:.0f} m (median of {o.flights})"


def field_text(f: SafeLandable) -> str:
    extra = [w for w in f.warnings] + ([f.rating_note] if f.rating_note else [])
    colour = f", {f.colour}" if f.colour else ""
    kind = f"{f.kind}{colour}{', emergency only (Kat C)' if f.emergency_only else ''}"
    return (f"{f.name} ({kind}, {f.field_elevation_m:.0f} m, {f.basis})"
            + (f" - caution: {'; '.join(extra)}" if extra else ""))  # fmt: skip


def route_lines(v: RouteView, assumptions: str) -> list[str]:
    r, h = v.route, v.heights
    lines = [
        f"{r.name}: {r.start.name} -> {r.end.name}, {r.length_m / 1000:.0f} km. {r.flights} "
        f"flights on {r.days} days ({r.fast_flights} fast); {r.reached_share:.0%} of those who "
        f"set off this way reached the end ({r.failed} landed out or used the engine before "
        f"it, {r.failed_at_airfield} landed at another airfield).",
    ]
    if h.commit_m_msl is None or h.commit_field is None:
        lines.append(f"Commit height: none - {h.no_field_reason}.")
    else:
        km = (h.field_from_end_m or 0.0) / 1000
        lines.append(f"Commit height at the start: {h.commit_m_msl:.0f} m (GPS), to "
                     f"{field_text(h.commit_field)}, {km:.0f} km from the end; limited by "
                     f"{h.limited_by}.")  # fmt: skip
        if h.start_field is None:
            lines.append("Point of no return: no usable field near the start area is in reach.")
        elif h.pnr_whole_way:
            lines.append(f"Point of no return: none - {h.start_field.name} stays in reach "
                         "along the whole route from the commit height.")  # fmt: skip
        elif h.pnr_along_m is None:
            lines.append(f"Point of no return: at the start - from the commit height "
                         f"{h.start_field.name} is not in reach.")  # fmt: skip
        else:
            lines.append(
                f"Point of no return: {h.pnr_along_m / 1000:.0f} km from the start "
                f"(back to {h.start_field.name}); after it you must reach {h.commit_field.name}."
            )
    if h.terrain_unknown:
        lines.append("Note: a field was left out because the terrain on its way is unknown.")
    lines.append(
        f"Observed (other pilots, never a safety height): fast pilots left at "
        f"{_obs(v.fast_start)} and arrived at {_obs(v.fast_arrival)}; all pilots left at "
        f"{_obs(v.all_start)} and arrived at {_obs(v.all_arrival)}."
    )
    if v.trap:
        lines.append("TRAP WARNING: " + "; ".join(v.trap_reasons) + ".")
    if h.fields_along:
        lines.append("Usable fields along the route: "
                     + "; ".join(field_text(f) for f in h.fields_along) + ".")  # fmt: skip
    else:
        lines.append("Usable fields along the route: none.")
    if assumptions:
        lines.append(f"Assumptions: {assumptions}")
    return lines


def area_label(area: Area, outgoing: Sequence[RouteView]) -> str:
    """One label per climb area (PO, 2026-11-30, B-044): the area and every route that starts
    there with its own commit height, busiest first, e.g. ``T5 → T4 3010 m · T9 3000 m``. An area
    where routes only end shows its name, so the ends of the lines can be found."""
    if not outgoing:
        return area.name
    parts = []
    for v in sorted(outgoing, key=lambda v: (-v.route.flights, v.route.number)):
        h = v.heights.commit_m_msl
        height = "no field" if h is None else f"{h:.0f} m"
        parts.append(f"{v.route.end.name} {height}{' TRAP' if v.trap else ''}")
    return f"{area.name} → " + " · ".join(parts)


def _clearance_m(at: Point, dangers: Sequence[Point]) -> float:
    return min((distance_m(*at, *d) for d in dangers), default=math.inf)


def label_position(centre: Point, dangers: Sequence[Point]) -> Point:
    """The area centre if no danger symbol is near it; else the nearest of 16 nearby spots that
    is clear, or the clearest of them all."""
    candidates = [centre] + [destination(*centre, b, r) for r in LABEL_MOVE_M
                             for b in range(0, 360, 45)]  # fmt: skip
    for spot in candidates:
        if _clearance_m(spot, dangers) >= LABEL_CLEAR_M:
            return spot
    return max(candidates, key=lambda spot: _clearance_m(spot, dangers))


def _area_labels(
    views: Sequence[RouteView], visible: bool, assumptions: str, dangers: Sequence[Point] = ()
) -> list[str]:
    starts: dict[int, list[RouteView]] = {}
    areas: dict[int, Area] = {}
    for v in views:
        starts.setdefault(v.route.start.number, []).append(v)
        areas[v.route.start.number] = v.route.start
        areas.setdefault(v.route.end.number, v.route.end)
    items = []
    for number in sorted(areas):
        area, outgoing = areas[number], starts.get(number, [])
        if outgoing:
            texts = [
                " ".join(route_lines(v, assumptions))
                for v in sorted(outgoing, key=lambda v: (-v.route.flights, v.route.number))
            ]
        else:
            ends = sorted(v.route.name for v in views if v.route.end.number == number)
            texts = [f"Climb area {area.name}: end of {', '.join(ends)}."]
        style = "route_trap_label" if any(v.trap for v in outgoing) else "route_label"
        name = area_label(area, outgoing)
        at = label_position((area.lat_deg, area.lon_deg), dangers)
        items.append(_point(*at, name, " | ".join(texts), style, visible=visible))
    return items


def _route_folders(maps: Maps) -> str:
    """Busy routes (``route_map_min``+ flights) on by default; the rest, and the points of no
    return, in layers that are off until switched on (PO, 2026-11-30: the map was unreadable).
    The commit heights are written once per climb area, not once per line (B-044)."""
    if not maps.routes:
        return ""
    main: list[str] = []
    more: list[str] = []
    pnrs: list[str] = []
    fields: dict[tuple[str, str, str], tuple[SafeLandable, list[str]]] = {}
    for v in maps.routes:
        r, h = v.route, v.heights
        busy = r.flights >= maps.route_map_min
        style = "route_trap" if v.trap else "route"
        desc = html.escape(" ".join(route_lines(v, maps.assumptions)))
        coords = " ".join(f"{lon:.6f},{lat:.6f},0" for lat, lon in r.path)
        items = [
            f"<Placemark><name>{r.name}</name><visibility>{int(busy)}</visibility>"
            f"<description>{desc}</description><styleUrl>#{style}</styleUrl><LineString>"
            "<tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode>"
            f"<coordinates>{coords}</coordinates></LineString></Placemark>",
        ]
        (main if busy else more).extend(items)
        if h.pnr_point is not None and not h.pnr_whole_way:
            text = " ".join(route_lines(v, maps.assumptions))
            pnrs.append(_point(*h.pnr_point, f"{r.name} no return", text, "pnr", visible=False))
        roles = [(f, f"along {r.name}") for f in h.fields_along]
        if h.commit_field is not None:
            roles.append((h.commit_field, f"commit target of {r.name}"))
        if h.start_field is not None and not h.pnr_whole_way:
            roles.append((h.start_field, f"way back before {r.name}'s point of no return"))
        for f, role in roles:
            entry = fields.setdefault((f.source, f.name, f.code), (f, []))
            if role not in entry[1]:
                entry[1].append(role)
    busy_views = [v for v in maps.routes if v.route.flights >= maps.route_map_min]
    quiet_views = [v for v in maps.routes if v.route.flights < maps.route_map_min]
    dangers = [(c.lat_deg, c.lon_deg) for c in maps.clusters]
    dangers += [(e.lat_deg, e.lon_deg) for e in maps.single_events]
    main += _arrows(busy_views, True) + _area_labels(busy_views, True, maps.assumptions, dangers)
    more += _arrows(quiet_views, False) + _area_labels(
        quiet_views, False, maps.assumptions, dangers
    )
    field_items = []
    for f, names in fields.values():
        colour = f.colour if f.colour in FIELD_COLOURS else "checked"
        field_items.append(_point(f.lat_deg, f.lon_deg, f.name,
                                  f"{field_text(f)}. Used as: {'; '.join(names)}.",
                                  f"field_{colour}"))  # fmt: skip
    traps = sum(v.trap for v in maps.routes)
    return (
        _folder(f"Routes: {len(busy_views)} flown by {maps.route_map_min}+ pilots (label at each "
                "climb area = commit height at the start for each route from there; orange = "
                f"trap warning, {traps} in all)", main)
        + _folder(f"Routes: {len(quiet_views)} more (5-{maps.route_map_min - 1} pilots)", more,
                  visible=False)
        + _folder("Routes: points of no return", pnrs, visible=False)
        + _folder(f"Usable fields of the routes: {len(field_items)}", field_items)
    )  # fmt: skip


def end_heading_deg(path: Sequence[Point]) -> float:
    """The way a line is flown: from its start to its end. The median path wobbles inside the
    end area, so its last legs can point backwards (R8 on the real data)."""
    if len(path) < 2:
        return 0.0
    return bearing_deg(*path[0], *path[-1])


def _arrows(views: Sequence[RouteView], visible: bool) -> list[str]:
    """One arrow at each line's end, except where lines end within ``ARROW_MERGE_M`` of an arrow
    already drawn and flown the same way (within ``ARROW_MERGE_DEG``): they share it. Trap
    arrows are drawn first and never share a plain arrow."""
    drawn: list[tuple[Point, float, bool]] = []
    items = []
    for v in sorted(views, key=lambda v: (not v.trap, -v.route.flights, v.route.number)):
        path = v.route.path
        heading = end_heading_deg(path)
        if any(
            trap == v.trap
            and distance_m(*end, *path[-1]) <= ARROW_MERGE_M
            and abs((h - heading + 180.0) % 360.0 - 180.0) <= ARROW_MERGE_DEG
            for end, h, trap in drawn
        ):
            continue
        drawn.append((path[-1], heading, v.trap))
        items.append(_arrow(path, TRAP_COLOUR if v.trap else ROUTE_COLOUR, visible))
    return items


def _arrow(path: Sequence[tuple[float, float]], colour: str, visible: bool) -> str:
    """An arrow at the route's end, pointing the way it is flown (the commit height is for the
    start)."""
    heading = end_heading_deg(path)
    lat, lon = path[-1]
    return (
        f"<Placemark><visibility>{int(visible)}</visibility><Style><IconStyle><color>{colour}"
        f"</color><scale>{ARROW_SCALE}</scale><heading>{heading:.0f}</heading><Icon><href>{ARROW_ICON}"
        "</href></Icon></IconStyle></Style>"
        f"<Point><coordinates>{lon:.6f},{lat:.6f},0</coordinates></Point></Placemark>"
    )


def write_routes_csv(maps: Maps, path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["route", "from_area", "to_area", "from_lat", "from_lon", "to_lat", "to_lon",
                    "length_km", "flights", "days", "fast_flights", "reached_share",
                    "landed_out_before_end", "landed_at_airfield_before_end",
                    "commit_m_msl_gps", "commit_field", "commit_field_km_from_end",
                    "commit_field_basis", "limited_by",
                    "no_field_reason", "point_of_no_return_km", "back_to_field", "trap",
                    "trap_reasons", "fast_start_median_m", "fast_start_flights",
                    "fast_arrival_median_m", "fast_arrival_flights", "all_start_median_m",
                    "all_start_flights", "all_arrival_median_m", "all_arrival_flights",
                    "terrain_unknown", "fields_along"])  # fmt: skip
        for v in maps.routes:
            r, h = v.route, v.heights
            if h.commit_m_msl is None:
                pnr = "n/a (no commit height)"
            elif h.start_field is None:
                pnr = "no field near the start in reach"
            elif h.pnr_whole_way:
                pnr = "none (way back open the whole way)"
            elif h.pnr_along_m is None:
                pnr = "at the start"
            else:
                pnr = f"{h.pnr_along_m / 1000:.1f}"
            w.writerow([
                r.name, r.start.name, r.end.name, f"{r.path[0][0]:.5f}", f"{r.path[0][1]:.5f}",
                f"{r.path[-1][0]:.5f}", f"{r.path[-1][1]:.5f}", f"{r.length_m / 1000:.1f}",
                r.flights, r.days, r.fast_flights, f"{r.reached_share:.2f}", r.failed,
                r.failed_at_airfield,
                "" if h.commit_m_msl is None else f"{h.commit_m_msl:.0f}",
                h.commit_field.name if h.commit_field else "",
                "" if h.field_from_end_m is None else f"{h.field_from_end_m / 1000:.1f}",
                h.commit_field.basis if h.commit_field else "", h.limited_by, h.no_field_reason,
                pnr, h.start_field.name if h.start_field else "", "yes" if v.trap else "no",
                "; ".join(v.trap_reasons), _csv_m(v.fast_start.median_m_msl), v.fast_start.flights,
                _csv_m(v.fast_arrival.median_m_msl), v.fast_arrival.flights,
                _csv_m(v.all_start.median_m_msl), v.all_start.flights,
                _csv_m(v.all_arrival.median_m_msl), v.all_arrival.flights,
                "yes" if h.terrain_unknown else "no",
                "; ".join(field_text(f) for f in h.fields_along),
            ])  # fmt: skip


def _csv_m(value: float | None) -> str:
    return "" if value is None else f"{value:.0f}"
