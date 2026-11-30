"""The maps as Google Earth layers (KML) and CSV tables (spec 005, AC7).

No pilot names, competition numbers or flight ids are written: only counts, days, positions and
heights. The files stay under ``data/`` (other pilots' flights, ADR-0007).
"""

from __future__ import annotations

import csv
import html
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from comp_prep.routes.flight import AIRFIELD_LANDING, ENGINE_SAVE, LOW_SAVE, OUTLANDING, Event
from comp_prep.routes.grid import Grid
from comp_prep.routes.maps import Cluster, ThermalSquare, TrafficSquare, danger_group

# KML colours are aabbggrr.
# Traffic: see-through yellow -> red bands (PO, 2026-11-30: the corridors must stand out).
TRAFFIC_BINS = [(200, "900000ff", "200 or more"), (100, "800045ff", "100-199"),
                (50, "7000a5ff", "50-99"), (0, "6000d7ff", "fewer than 50")]  # fmt: skip
# Thermals: dots, light blue (weak climb) -> purple (strong), never the traffic colours.
THERMAL_BINS = [(2.5, "ff800080", "2.5 m/s or more"), (2.0, "ffd30094", "2.0-2.5 m/s"),
                (1.5, "ffe22b8a", "1.5-2.0 m/s"), (1.0, "ffe16941", "1.0-1.5 m/s"),
                (-99.0, "ffface87", "below 1.0 m/s")]  # fmt: skip
QUIET_COLOUR = "40ffffff"  # faint white: routes flown by fewer pilots
DOT_ICON = "http://maps.google.com/mapfiles/kml/shapes/shaded_dot.png"
DANGER_STYLE = {
    OUTLANDING: ("ff0000ff", "http://maps.google.com/mapfiles/kml/shapes/caution.png"),
    ENGINE_SAVE: ("ff00a5ff", "http://maps.google.com/mapfiles/kml/shapes/caution.png"),
    AIRFIELD_LANDING: ("ffff8000", "http://maps.google.com/mapfiles/kml/shapes/airports.png"),
    LOW_SAVE: ("ff00ffff", "http://maps.google.com/mapfiles/kml/shapes/arrow-down.png"),
}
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
    return "".join(out)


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
            name = f"{len(c.events)} x {kind} ({c.days} day{'s' if c.days != 1 else ''}{extra})"
            desc = "; ".join(f"{e.day} {e.kind}: {e.detail}" for e in c.events)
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
