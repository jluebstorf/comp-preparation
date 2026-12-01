"""The task sheet: one PDF, A5 portrait, per option a map page and a table page (spec 006, AC7).

Readable in black and white: safety labels are words, gap legs are dashed, heights are numbers in
boxes. Every page carries the disclaimer and the assumptions.
"""

from __future__ import annotations

import math
import textwrap
from collections.abc import Callable, Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # no screen needed; must come before pyplot

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.colors import LightSource
from matplotlib.figure import Figure
from matplotlib.patches import Circle, Wedge

from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable
from comp_prep.geo.terrain import ATTRIBUTION, Terrain
from comp_prep.routes.network import distance_to_path_m
from comp_prep.routes.network_file import Network
from comp_prep.task.aat import PLANNED, AatPlan, TurnRow, hm
from comp_prep.task.areas import areas_of
from comp_prep.task.critical import (
    COMMIT,
    FEW_FIELDS,
    FINAL,
    NO_FIELD,
    NO_WAY_BACK,
    PNR,
    TRAP,
    CriticalPoint,
    critical_points,
)
from comp_prep.task.model import CYLINDER, LINE, SECTOR, Task
from comp_prep.task.placement import Label, place_labels
from comp_prep.task.planner import (
    CAUTION,
    LABEL_RANK,
    NO_ROUTE_DATA,
    OK,
    UNSAFE,
    Option,
    where,
)

A5_IN = (5.83, 8.27)
DISCLAIMER = (
    "Planning aid only - never replaces the flight computer's live reach calculation or your "
    "judgement."
)
LABEL_COLOUR = {OK: "#1f4e9c", CAUTION: "#c46a00", UNSAFE: "#c00000"}
FIELD_NAMES_KM = 5.0  # fields this close to the option's path are named on the map
FIELDS_SHOWN_KM = 15.0
TERRAIN_PIXELS = 300
MAIN_PT = 12  # main line of each critical point (AC7: at least 12 pt at A5)
DETAIL_PT = 8.5
M_PER_DEG = 111_195.0


def _xy(lat: float, lon: float, lat0: float) -> tuple[float, float]:
    return lon * math.cos(math.radians(lat0)), lat


def _extent(points: Sequence[tuple[float, float]], aspect: float) -> tuple[float, ...]:
    """(lat_min, lat_max, lon_min, lon_max) around the points, padded, at the axes' aspect."""
    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    lat0 = (min(lats) + max(lats)) / 2
    k = math.cos(math.radians(lat0))
    height = (max(lats) - min(lats)) * 1.12 + 0.05
    width = (max(lons) - min(lons)) * k * 1.12 + 0.05
    if width / height > aspect:
        height = width / aspect
    else:
        width = height * aspect
    clat, clon = lat0, (min(lons) + max(lons)) / 2
    return clat - height / 2, clat + height / 2, clon - width / 2 / k, clon + width / 2 / k


def _terrain_image(terrain: Terrain, box: tuple[float, ...]) -> np.ndarray:
    lat_min, lat_max, lon_min, lon_max = box
    ny = TERRAIN_PIXELS
    nx = max(2, int(ny * (lon_max - lon_min) * math.cos(math.radians((lat_min + lat_max) / 2))
                    / (lat_max - lat_min)))  # fmt: skip
    lats = np.linspace(lat_max, lat_min, ny)
    lons = np.linspace(lon_min, lon_max, nx)
    grid_lon, grid_lat = np.meshgrid(lons, lats)
    z = terrain.heights_m(grid_lat, grid_lon)
    z = np.where(np.isfinite(z), z, 0.0)
    cell_m = (lat_max - lat_min) * M_PER_DEG / ny
    shade = LightSource(azdeg=315, altdeg=45).shade(
        z, cmap=plt.get_cmap("gist_earth"), vert_exag=1.0, dx=cell_m, dy=cell_m,
        blend_mode="soft", vmin=-200, vmax=3000,
    )  # fmt: skip
    rgb = np.asarray(shade)[..., :3]
    return 0.45 * rgb + 0.55  # light, so lines and numbers stand out


def _header(
    fig: Figure, task: Task, option: Option, n: int, total: int, page: str, made_on: str
) -> None:
    fig.text(0.04, 0.975, f"{task.name}  (sheet of {made_on})", fontsize=11, weight="bold",
             va="top")  # fmt: skip
    fig.text(0.04, 0.952, f"Option {n} of {total}: {option.title} - {page}", fontsize=9, va="top")
    fig.text(
        0.96, 0.975, option.label, fontsize=13, weight="bold", va="top", ha="right",
        color="white", bbox={"facecolor": LABEL_COLOUR[option.label], "edgecolor": "none",
                             "boxstyle": "round,pad=0.25"},
    )  # fmt: skip
    fig.text(0.96, 0.935, f"route {option.length_m / 1000:.0f} km, "
             f"{option.known_share * 100:.0f} % known", fontsize=7.5, va="top",
             ha="right")  # fmt: skip
    if option.aat is not None:
        plan = option.aat
        fig.text(0.04, 0.935, f"AAT planned {plan.planned_m / 1000:.0f} km = "
                 f"{hm(plan.planned_s)} at {plan.speed_kmh:.0f} km/h (min. time "
                 f"{hm(plan.min_time_s)})",
                 fontsize=7.5, weight="bold", va="top")  # fmt: skip


def _footer(fig: Figure, assumptions: str) -> None:
    fig.text(0.04, 0.052, DISCLAIMER, fontsize=7, weight="bold", va="top")
    text = "Assumptions: " + assumptions + " " + ATTRIBUTION
    fig.text(0.04, 0.036, "\n".join(textwrap.wrap(text, 175)), fontsize=3.6, va="top")


def _map_page(
    pdf: PdfPages,
    task: Task,
    option: Option,
    n: int,
    total: int,
    points: list[CriticalPoint],
    network: Network,
    fields: Sequence[SafeLandable],
    terrain: Terrain,
    assumptions: str,
    made_on: str,
) -> None:
    fig = plt.figure(figsize=A5_IN)
    ax = fig.add_axes((0.04, 0.09, 0.92, 0.83))
    path = option.path
    everything = path + [(p.lat_deg, p.lon_deg) for p in task.points]
    box = _extent(everything, 0.92 * A5_IN[0] / (0.83 * A5_IN[1]))
    lat0 = (box[0] + box[1]) / 2
    k = math.cos(math.radians(lat0))
    image = _terrain_image(terrain, box)
    ax.imshow(image, extent=(box[2] * k, box[3] * k, box[0], box[1]), origin="upper",
              interpolation="bilinear", zorder=0)  # fmt: skip

    def xy(lat: float, lon: float) -> tuple[float, float]:
        return _xy(lat, lon, lat0)

    # task: legs and zones; AAT areas as the planner reads them (a symmetric sector is turned
    # from its legs), keyed by their place among the points
    labels: list[Label] = []
    tx, ty = zip(*(xy(p.lat_deg, p.lon_deg) for p in task.points), strict=True)
    ax.plot(tx, ty, color="black", lw=0.6, ls=(0, (4, 3)), zorder=2)
    areas = {a.index + 1: a for a in areas_of(task)} if task.aat else {}
    for i, tp in enumerate(task.points):
        x, y = xy(tp.lat_deg, tp.lon_deg)
        r = tp.zone.radius_m / M_PER_DEG
        zone = tp.zone
        area = areas.get(i)
        if area is not None and (area.sides is not None or area.inner_m > 0):
            # bearings clockwise from north -> angles anticlockwise from east
            sides = area.sides or (0.0, 360.0)
            ax.add_patch(Wedge((x, y), r, 90 - sides[1], 90 - sides[0],
                               width=r - area.inner_m / M_PER_DEG, fill=False,
                               color="black", lw=0.6, zorder=2))  # fmt: skip
        elif (
            zone.kind == SECTOR
            and zone.start_radial_deg is not None
            and (zone.end_radial_deg is not None)
        ):
            ax.add_patch(Wedge((x, y), r, 90 - zone.end_radial_deg, 90 - zone.start_radial_deg,
                               width=r - zone.inner_radius_m / M_PER_DEG, fill=False,
                               color="black", lw=0.6, zorder=2))  # fmt: skip
        elif zone.kind == CYLINDER or (zone.kind != LINE and tp.role != "start"):
            ax.add_patch(Circle((x, y), r, fill=False, color="black", lw=0.6, zorder=2))
        ax.plot(x, y, marker="^" if tp.role == "start" else "s" if tp.role == "finish" else "o",
                ms=4, color="black", zorder=3)  # fmt: skip
        labels.append(
            Label(
                x,
                y,
                tp.name,
                PRIORITY_TURNPOINT,
                {
                    "fontsize": 6,
                    "weight": "bold",
                    "zorder": 6,
                    "bbox": {"facecolor": "white", "edgecolor": "none", "alpha": 0.7, "pad": 0.5},
                },
            )
        )
    # danger clusters
    for d in network.danger:
        x, y = xy(d.lat_deg, d.lon_deg)
        ax.plot(x, y, marker="X", ms=3 + min(d.events, 6), color="#c00000", mec="white",
                mew=0.4, zorder=3)  # fmt: skip
    # usable fields near the option
    for f in fields:
        dist = distance_to_path_m((f.lat_deg, f.lon_deg), path) / 1000
        if dist > FIELDS_SHOWN_KM:
            continue
        x, y = xy(f.lat_deg, f.lon_deg)
        checked = f.basis == CHECKED_BY_PO
        ax.plot(x, y, marker="^", ms=4.5, mfc="#1a8f1a" if checked else "white",
                mec="#1a8f1a", mew=0.8, zorder=4)  # fmt: skip
        if dist <= FIELD_NAMES_KM:
            labels.append(Label(x, y, f.name, PRIORITY_FIELD,
                                {"fontsize": 4.5, "color": "#0d5c0d", "zorder": 4},
                                droppable=True))  # fmt: skip
    # the option, leg by leg
    for result in option.legs:
        colour = LABEL_COLOUR[result.label]
        lx, ly = zip(*(xy(*p) for p in result.leg.path), strict=True)
        ax.plot(lx, ly, color=colour, lw=2.0, ls="-" if result.leg.route else (0, (5, 2.5)),
                zorder=5, solid_capstyle="round")  # fmt: skip
    if option.aat is not None:
        labels.extend(_turn_marks(ax, option.aat, xy))
    labels.extend(_point_labels(ax, points, xy))
    # scale bar (20 km) and legend line
    x0, y0 = box[2] * k + (box[3] - box[2]) * k * 0.04, box[0] + (box[1] - box[0]) * 0.03
    bar = 20_000 / M_PER_DEG
    ax.plot([x0, x0 + bar], [y0, y0], color="black", lw=2, zorder=9)
    ax.text(x0 + bar / 2, y0 + (box[1] - box[0]) * 0.008, "20 km", ha="center", fontsize=6,
            zorder=9)  # fmt: skip
    ax.set_xlim(box[2] * k, box[3] * k)
    ax.set_ylim(box[0], box[1])
    ax.set_aspect("equal")
    ax.set_xticks([])
    ax.set_yticks([])
    place_labels(ax, labels)  # after the limits: positions are measured on the final map
    legend = (
        "Heights: m MSL (GPS), at least, before leaving a climb area. FG: final glide; * and "
        "dashed box: computed, no flights; C / U: CAUTION / UNSAFE; 1st / 2nd: flying order.\n"
        "Thick route line: solid = known route, dashed = computed. Thin black dashed: task legs. "
        "Dotted line (ring at the point): joins a label to its point.\nBig black X: point of no "
        "return; small red x: past outlandings. Green triangle: field checked by you; white: "
        "rated online only."
    )
    wrapped = "\n".join(line for part in legend.split("\n") for line in textwrap.wrap(part, 175))
    fig.text(0.04, 0.086, wrapped, fontsize=4.6, va="top")
    _header(fig, task, option, n, total, "map", made_on)
    _footer(fig, assumptions)
    pdf.savefig(fig)  # type: ignore[no-untyped-call]  # matplotlib has no types here
    plt.close(fig)


Entry = list[tuple[str, float, str, str]]  # lines: (text, size, weight, colour)


XY = Callable[[float, float], tuple[float, float]]
PRIORITY_HEIGHT = 0  # placed first: a height must stay on the map
PRIORITY_WARNING = 1
PRIORITY_TURNPOINT = 2
PRIORITY_TURN = 3
PRIORITY_NOTE = 4
PRIORITY_FIELD = 5  # dropped when there is no room (the triangle stays)
ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}
PNR_SAME_DEG = 2000 / M_PER_DEG  # points of no return closer than 2 km share one label


def _turn_marks(ax: Axes, plan: AatPlan, xy: XY) -> list[Label]:
    """The planned turn in each area (star) and the nearer / farther choices (open diamonds)."""
    labels = []
    for area in plan.areas:
        for row in area.rows:
            x, y = xy(*row.choice.point)
            if row.role == PLANNED:
                ax.plot(x, y, marker="*", ms=10, color="black", mec="white", mew=0.5, zorder=7)
                continue
            ax.plot(x, y, marker="D", ms=4.5, mfc="white", mec="black", mew=0.9, zorder=7)
            labels.append(Label(x, y, f"{row.role} {hm(row.delta_s, signed=True)}",
                                PRIORITY_TURN, {"fontsize": 5, "weight": "bold", "zorder": 7,
                                                "bbox": {"facecolor": "white", "edgecolor": "none",
                                                         "alpha": 0.7, "pad": 0.3}}))  # fmt: skip
    return labels


def _height_line(p: CriticalPoint) -> str:
    prefix = "FG " if p.kind == FINAL else ""
    mark = "*" if p.computed else ""  # computed, no flights (ADR-0013)
    word = "" if p.label == OK else f" {p.label[0]}"  # C / U: readable in grey print
    return f"{prefix}{p.height_text}{mark}{word}"


def height_boxes(points: Sequence[CriticalPoint]) -> list[list[CriticalPoint]]:
    """Commit and final-glide heights grouped by place: a climb area the way leaves twice (out
    and back) gets one box with both heights in flying order."""
    groups: dict[tuple[str, float, float], list[CriticalPoint]] = {}
    for p in points:
        if p.kind in (COMMIT, FINAL):
            key = (p.where, round(p.lat_deg, 3), round(p.lon_deg, 3))
            groups.setdefault(key, []).append(p)
    return list(groups.values())


def _point_labels(ax: Axes, points: Sequence[CriticalPoint], xy: XY) -> list[Label]:
    labels = []
    for group in height_boxes(points):
        worst = max(group, key=lambda p: LABEL_RANK.get(p.label, 0))
        colour = LABEL_COLOUR.get(worst.label, "black")
        x, y = xy(group[0].lat_deg, group[0].lon_deg)
        ax.plot(x, y, marker="o", ms=3, color=colour, zorder=7)
        lines = [_height_line(p) for p in group]
        if len(lines) > 1:  # the reading rule is on the box itself (review 2026-12-01)
            lines = [f"{ORDINALS.get(i, f'{i}th')} {line}" for i, line in enumerate(lines, 1)]
        labels.append(Label(x, y, "\n".join(lines), PRIORITY_HEIGHT, ring=True, style={
            "fontsize": 8, "weight": "bold", "zorder": 8, "multialignment": "center",
            "bbox": {"facecolor": "white", "edgecolor": colour, "lw": 1.0,
                     "ls": "--" if any(p.computed for p in group) else "-",
                     "boxstyle": "round,pad=0.2"}}))  # fmt: skip
    pnr_seen: dict[tuple[float, float], Label] = {}
    for p in points:
        x, y = xy(p.lat_deg, p.lon_deg)
        if p.kind == PNR:
            ax.plot(x, y, marker="x", ms=6, mew=1.5, color="black", zorder=7)
            near = next((lab for spot, lab in pnr_seen.items()
                         if math.hypot(spot[0] - x, spot[1] - y) < PNR_SAME_DEG), None)  # fmt: skip
            if near is not None:  # two points of no return at one spot: one label (review)
                count = int(near.text.split("x")[-1]) + 1 if "x" in near.text else 2
                near.text = f"PNR x{count}"
                continue
            label = Label(x, y, "PNR", PRIORITY_NOTE,
                          {"fontsize": 5.5, "weight": "bold", "zorder": 7})  # fmt: skip
            pnr_seen[(x, y)] = label
            labels.append(label)
        elif p.kind in (NO_FIELD, NO_WAY_BACK, TRAP):
            text = {NO_FIELD: "NO FIELD", NO_WAY_BACK: "NO WAY BACK", TRAP: "TRAP"}[p.kind]
            labels.append(
                Label(
                    x,
                    y,
                    text,
                    PRIORITY_WARNING,
                    {
                        "fontsize": 7.5,
                        "weight": "bold",
                        "color": "white",
                        "zorder": 8,
                        "bbox": {"facecolor": LABEL_COLOUR[UNSAFE], "boxstyle": "round,pad=0.2"},
                    },
                    ring=True,
                )
            )
        elif p.kind == FEW_FIELDS:
            labels.append(
                Label(
                    x,
                    y,
                    "few fields",
                    PRIORITY_NOTE,
                    {
                        "fontsize": 5.5,
                        "style": "italic",
                        "zorder": 7,
                        "bbox": {
                            "facecolor": "white",
                            "edgecolor": "black",
                            "lw": 0.4,
                            "boxstyle": "round,pad=0.15",
                        },
                    },
                )
            )
    return labels


def _row_height(row: TurnRow) -> str:
    if row.no_field:
        return "NO FIELD"
    return f"min {row.commit_m_msl:.0f} m" if row.commit_m_msl is not None else ""


def _aat_entries(plan: AatPlan) -> list[Entry]:
    """AC12: the plan against the time, then per area nearer / planned / farther."""
    head: Entry = [
        (
            f"AAT plan {plan.planned_m / 1000:.0f} km = {hm(plan.planned_s)}",
            MAIN_PT,
            "bold",
            "black",
        ),
    ]
    explained = (f"at {plan.speed_kmh:.0f} km/h ({plan.speed_note}); minimum time "
                 f"{hm(plan.min_time_s)}; times = planned distance / speed. min = the highest "
                 "commit height of the legs into and out of the turn.")  # fmt: skip
    head.extend(("    " + line, DETAIL_PT, "normal", "#333333")
                for line in textwrap.wrap(explained, 86))  # fmt: skip
    if plan.note:
        head.extend(("    " + line, DETAIL_PT, "bold", LABEL_COLOUR[UNSAFE])
                    for line in textwrap.wrap(plan.note.upper(), 70))  # fmt: skip
    head.append(("", 4, "normal", "black"))
    entries = [head]
    for area in plan.areas:
        entry: Entry = [(f"Area {area.area.name}", 10, "bold", "black")]
        for row in area.rows:
            colour = "black" if row.label == OK else LABEL_COLOUR[row.label]
            word = "" if row.label == OK else f"  {row.label}"
            delta = f"{row.delta_m / 1000:+.0f} km {hm(row.delta_s, signed=True)}"
            change = f"by {hm(row.be_here_s or 0)}" if row.role == PLANNED else delta
            entry.append((f"{row.role}: {change}  {_row_height(row)}{word}", MAIN_PT, "bold",
                          colour))  # fmt: skip
            detail = row.choice.text + (", be here by this time after the start"
                                        if row.role == PLANNED else "")  # fmt: skip
            entry.extend(("    " + line, DETAIL_PT, "normal", "#333333")
                         for line in textwrap.wrap(detail, 86))  # fmt: skip
            for reason in row.reasons if row.label != OK else ():
                entry.extend(("    " + line, DETAIL_PT, "bold", colour)
                             for line in textwrap.wrap(f"{row.label}: {reason}", 70))  # fmt: skip
        entry.append(("", 4, "normal", "black"))
        entries.append(entry)
    return entries


def _summary(option: Option) -> Entry:
    """UNSAFE reasons in full; the CAUTION ones counted (each is marked on its own line too)."""
    if option.label == OK:
        return [("OK: every part has route data, a checked field and a reachable commit height.",
                 DETAIL_PT, "normal", "black"), ("", 6, "normal", "black")]  # fmt: skip
    entry: Entry = [(f"{option.label} because:", 10, "bold", LABEL_COLOUR[option.label])]
    unsafe = [r for r in option.legs if r.label == UNSAFE]
    seen: set[str] = set()
    for result in unsafe:
        for reason in result.reasons:
            line = f"- {where(result.leg)}: {reason}"
            if line in seen or reason.startswith(NO_ROUTE_DATA):
                continue
            seen.add(line)
            entry.extend((t, DETAIL_PT, "normal", "black") for t in textwrap.wrap(line, 80))
    gaps = sum(r.leg.route is None for r in option.legs)
    others = [r for r in option.legs if r.label == CAUTION]
    if gaps:
        entry.append((f"- {gaps} part(s) without route data: heights computed, no flights "
                      "(dashed on the map)", DETAIL_PT, "normal", "black"))  # fmt: skip
    if others:
        entry.append((f"- {len(others)} part(s) CAUTION: marked CAUTION below, with the reasons",
                      DETAIL_PT, "normal", "black"))  # fmt: skip
    entry.append(("", 6, "normal", "black"))
    return entry


def _entries(points: list[CriticalPoint]) -> list[Entry]:
    """One entry per decision point; a point of no return joins the line it belongs to."""
    entries: list[Entry] = []
    last_commit: Entry | None = None
    for p in points:
        colour = LABEL_COLOUR.get(p.label, "black") if p.label != OK else "black"
        if p.kind in (PNR, NO_WAY_BACK) and last_commit is not None:
            last_commit.insert(-1, (f"    then {p.what} {p.where}", DETAIL_PT, "normal",
                                    "#333333"))  # fmt: skip
            continue
        word = "" if p.label in (OK, "") else f"  {p.label}"
        if p.kind in (COMMIT, FINAL):
            arrow = "final glide" if p.kind == FINAL else f"-> {p.target}"
            computed = " computed" if p.computed else ""
            main = f"km {p.along_km:.0f}  {p.where} {arrow}:  min {p.height_text}{computed}{word}"
        elif p.kind == NO_FIELD:
            main = f"km {p.along_km:.0f}  {p.where} -> {p.target}:  NO FIELD"
        elif p.kind == FEW_FIELDS:
            main = f"{p.where}  few fields"
        elif p.kind == TRAP:
            main = f"km {p.along_km:.0f}  TRAP after {p.where}"
        else:
            main = f"km {p.along_km:.0f}  {p.what}"
        entry: Entry = [
            (line if i == 0 else "    " + line, MAIN_PT, "bold", colour)
            for i, line in enumerate(textwrap.wrap(main, 46))
        ]
        entry.extend(("    " + line, DETAIL_PT, "normal", "#333333")
                     for line in textwrap.wrap(p.note, 86))  # fmt: skip
        for reason in p.reasons:
            entry.extend(("    " + line, DETAIL_PT, "bold", colour)
                         for line in textwrap.wrap(f"{p.label}: {reason}", 70))  # fmt: skip
        entry.append(("", 4, "normal", "black"))
        entries.append(entry)
        if p.kind in (COMMIT, FINAL, NO_FIELD):
            last_commit = entry
    return entries


def _table_pages(
    pdf: PdfPages,
    task: Task,
    option: Option,
    n: int,
    total: int,
    points: list[CriticalPoint],
    assumptions: str,
    made_on: str,
) -> None:
    pages: list[Entry] = [[]]
    used = 0.0
    room = 0.80 * A5_IN[1] * 72  # points of height for the table
    aat = _aat_entries(option.aat) if option.aat is not None else []
    for entry in [*aat, _summary(option), *_entries(points)]:
        height = sum(size * 1.3 for _, size, _, _ in entry)
        if used + height > room and pages[-1]:  # an entry is never split over two pages
            pages.append([])
            used = 0.0
        pages[-1].extend(entry)
        used += height
    for i, page in enumerate(pages, 1):
        fig = plt.figure(figsize=A5_IN)
        y = 0.905
        for text, size, weight, colour in page:
            fig.text(0.05, y, text, fontsize=size, weight=weight, color=colour, va="top")
            y -= size * 1.3 / (A5_IN[1] * 72)
        name = "critical points" + (f" ({i}/{len(pages)})" if len(pages) > 1 else "")
        _header(fig, task, option, n, total, name, made_on)
        _footer(fig, assumptions)
        pdf.savefig(fig)  # type: ignore[no-untyped-call]  # matplotlib has no types here
        plt.close(fig)


def write_sheet(
    path: Path,
    task: Task,
    options: Sequence[Option],
    network: Network,
    fields: Sequence[SafeLandable],
    terrain: Terrain,
    assumptions: str,
    made_on: str,
) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with PdfPages(tmp) as pdf:
        for n, option in enumerate(options, 1):
            points = critical_points(option)
            _map_page(pdf, task, option, n, len(options), points, network, fields, terrain,
                      assumptions, made_on)  # fmt: skip
            _table_pages(pdf, task, option, n, len(options), points, assumptions, made_on)
        info = pdf.infodict()
        info["Title"] = f"Task sheet {task.name}"
    tmp.replace(path)
