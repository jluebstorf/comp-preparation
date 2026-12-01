"""``comp-prep task <file>``: route options and critical heights for the day's task (spec 006)."""

from __future__ import annotations

import dataclasses
import re
import time
from datetime import date
from pathlib import Path

import duckdb

from comp_prep.cards.polar import Polar, PolarError
from comp_prep.cards.settings import SettingsError, read_settings
from comp_prep.cards.wind import headwind
from comp_prep.geo.cup import CupError, turnpoint_names
from comp_prep.geo.safety import StaleDatabaseError, landables_for_safety
from comp_prep.geo.terrain import Terrain, tiles_for_box
from comp_prep.routes.network_file import NetworkFileError, read_network
from comp_prep.task.aat import AatPlanner, hm
from comp_prep.task.areas import areas_of
from comp_prep.task.critical import critical_points
from comp_prep.task.model import Task, TaskFileError, check_task
from comp_prep.task.planner import Option, Planner
from comp_prep.task.tskfile import read_task

TERRAIN_MARGIN_DEG = 0.3
SPEED_KMH = (50.0, 200.0)  # AC10: a speed outside this is refused


def organisers_cup(inbox: Path) -> Path | None:
    """The newest competition's turnpoint file (to warn about unknown turnpoints), if any."""
    from comp_prep.geo.run import GeoInputError, find_inputs

    try:
        return find_inputs(inbox).cup
    except GeoInputError as error:
        print(f"  Note: turnpoints not checked against the organisers' file ({error})")
        return None


def print_task(task: Task) -> None:
    kind = "assigned area task" if task.aat else "racing task"
    print(f"Task '{task.name}': {kind}, {len(task.turnpoints)} turnpoint(s), "
          f"{task.distance_m / 1000:.1f} km centre to centre")  # fmt: skip
    legs = task.leg_lengths_m()
    for i, tp in enumerate(task.points):
        leg = f"  (+{legs[i - 1] / 1000:.1f} km)" if i else ""
        print(f"  {tp.role:6} {tp.name}: {tp.zone.text()}{leg}")
    if task.finish_min_m is not None:
        ref = "above ground" if task.finish_min_above_ground else "MSL"
        print(f"  minimum finish height: {task.finish_min_m:.0f} m {ref}")
    for warning in task.warnings:
        print(f"  WARNING: {warning}")


def print_aat(option: Option) -> None:
    plan = option.aat
    if plan is None:
        return
    print(f"    planned {plan.planned_m / 1000:.0f} km = {hm(plan.planned_s)} at "
          f"{plan.speed_kmh:.0f} km/h (minimum time {hm(plan.min_time_s)})")  # fmt: skip
    if plan.note:
        print(f"    ! {plan.note}")
    for area in plan.areas:
        print(f"    {area.area.name}:")
        for row in area.rows:
            height = "NO field" if row.no_field else (
                f"{row.commit_m_msl:.0f} m" if row.commit_m_msl is not None else "-")  # fmt: skip
            change = (
                ""
                if row.role == "planned"
                else f" {row.delta_m / 1000:+.0f} km {hm(row.delta_s, signed=True)}"
            )
            when = f", be here by {hm(row.be_here_s)} after start" if row.be_here_s else ""
            print(f"      {row.role:8} {row.choice.text}{change}: {height} {row.label}{when}")


def safe_name(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", text).strip("_")[:60] or "task"


def run_task(
    *,
    task_file: Path,
    network_path: Path,
    flights_db: Path,
    geo_db: Path,
    checked_path: Path,
    safety_settings_path: Path,
    terrain_dir: Path,
    organisers_cup: Path | None,
    out: Path,
    finish_min_m_msl: float | None = None,
    speed_kmh: float | None = None,
    today: date | None = None,
) -> int:
    started = time.monotonic()
    try:
        task = read_task(task_file)
        if finish_min_m_msl is not None:  # from the briefing (SeeYou files carry none)
            task = check_task(dataclasses.replace(task, finish_min_m=finish_min_m_msl,
                                                  finish_min_above_ground=False))  # fmt: skip
    except (TaskFileError, OSError) as error:
        print(f"Cannot read the task: {error}. No sheet was written.")
        return 2
    print_task(task)
    if organisers_cup is not None:
        try:
            known = turnpoint_names(organisers_cup)
        except (CupError, OSError) as error:
            print(f"  WARNING: the organisers' turnpoint file could not be read ({error})")
        else:
            for tp in task.points:
                if tp.name not in known:
                    print(
                        f"  WARNING: {tp.name} is not in the organisers' turnpoint file "
                        f"({organisers_cup.name}); its position from the task file is used"
                    )
    if task.aat:
        if task.task_time_s is None:
            print("Cannot plan: this AAT has no minimum time in the task file. No sheet was "
                  "written.")  # fmt: skip
            return 2
        try:
            areas = areas_of(task)
        except TaskFileError as error:
            print(f"Cannot plan: {error}. No sheet was written.")
            return 2
        for area in areas:
            if area.sides is not None:  # check these against the briefing (AC10)
                print(f"  area {area.name}: sector {area.outer_m / 1000:g} km from "
                      f"{area.sides[0]:.0f} to {area.sides[1]:.0f} deg clockwise (opens towards "
                      f"{area.axis_deg:.0f} deg)")  # fmt: skip
    elif speed_kmh is not None:
        print("  Note: --speed is used only for assigned area tasks; this is a racing task.")
    try:
        network = read_network(network_path)
    except NetworkFileError as error:
        print(f"Cannot plan: {error}.")
        return 2
    speed_note = ""
    if task.aat:
        if speed_kmh is None:
            if network.aat_speed_kmh is None:
                print("Cannot plan: no typical AAT speed from past results; give your expected "
                      "speed with --speed <km/h>. No sheet was written.")  # fmt: skip
                return 2
            speed_kmh = network.aat_speed_kmh
            speed_note = (f"typical AAT speed of the fast 15 m pilots ({network.aat_speed_days} "
                          "past AAT days); give your own with --speed")  # fmt: skip
        else:
            speed_note = "your speed (--speed)"
        if not SPEED_KMH[0] <= speed_kmh <= SPEED_KMH[1]:
            print(f"Cannot plan: a speed of {speed_kmh:g} km/h is outside "
                  f"{SPEED_KMH[0]:.0f}-{SPEED_KMH[1]:.0f} km/h. No sheet was written.")  # fmt: skip
            return 2
        print(f"  minimum time {hm(task.task_time_s or 0)}; speed {speed_kmh:.0f} km/h "
              f"({speed_note})")  # fmt: skip
    if flights_db.exists() and flights_db.stat().st_mtime > network_path.stat().st_mtime:
        print(f"Cannot plan: {network_path} is older than the flight database; run comp-prep "
              "routes first.")  # fmt: skip
        return 2
    try:
        safety = read_settings(safety_settings_path)
        polar = Polar.from_points(safety.polar_points, safety.sink_factor)
        fields = landables_for_safety(geo_db, checked_path)
        wind = headwind(flights_db, safety)
        glide = polar.best_glide(wind.kmh)
    except (SettingsError, PolarError, StaleDatabaseError) as error:
        print(f"Cannot plan: {error}.")
        return 2
    except duckdb.Error as error:
        print(f"Cannot plan: a database cannot be read ({type(error).__name__}); close other "
              "comp-prep runs, or run comp-prep geo and comp-prep flights again.")  # fmt: skip
        return 2
    lats = [p.lat_deg for p in task.points] + [a.lat_deg for a in network.areas.values()]
    lons = [p.lon_deg for p in task.points] + [a.lon_deg for a in network.areas.values()]
    terrain = Terrain(terrain_dir)
    load = terrain.prepare(
        tiles_for_box(min(lats) - TERRAIN_MARGIN_DEG, max(lats) + TERRAIN_MARGIN_DEG,
                      min(lons) - TERRAIN_MARGIN_DEG, max(lons) + TERRAIN_MARGIN_DEG),
        offline=True,
    )  # fmt: skip
    options: list[Option]
    if task.aat and speed_kmh is not None:
        aat = AatPlanner(task, network, fields, speed_kmh=speed_kmh, speed_note=speed_note,
                         ratio=glide.ratio, terrain=terrain, safety=safety)  # fmt: skip
        options, max_gap_km = aat.options(), aat.settings.max_gap_km
    else:
        planner = Planner(task, network, fields, ratio=glide.ratio, terrain=terrain,
                          safety=safety)  # fmt: skip
        options, max_gap_km = planner.options(), planner.settings.max_gap_km
    if not options and task.aat:
        print(f"No way around the task was found with any turns near the time at {speed_kmh:.0f} "
              f"km/h (areas more than {max_gap_km:.0f} km from every climb area?); try another "
              "--speed. No sheet was written.")  # fmt: skip
        return 1
    if not options:
        print(f"No way around the task was found (turnpoints more than {max_gap_km:.0f} km "
              "from every climb area?). No sheet was written.")  # fmt: skip
        return 1
    assumptions = " ".join(safety.lines()) + (
        f" Headwind used: {wind.note}; glide ratio over the ground {glide.ratio:.1f}."
    )
    print(f"Route options ({len(options)}):")
    for n, option in enumerate(options, 1):
        print(f"  Option {n} ({option.title}): {option.label}, {option.length_m / 1000:.0f} km, "
              f"{option.known_share * 100:.0f} % on known routes")  # fmt: skip
        if option.aat is not None:
            print_aat(option)
        for point in critical_points(option):
            print(f"    - {point.where}: {point.what}"
                  + (f" {point.height_text}" if point.height_text else "")
                  + (f" ({point.note})" if point.note else ""))  # fmt: skip
        for place, reason in option.reasons:
            print(f"    ! {place}: {reason}")
    from comp_prep.task.sheet import write_sheet

    made_on = (today or date.today()).isoformat()
    out.mkdir(parents=True, exist_ok=True)
    pdf = out / f"{made_on}-{safe_name(task.name)}.pdf"
    try:
        write_sheet(pdf, task, options, network, fields, terrain, assumptions, made_on)
    except OSError as error:
        print(f"Could not write the sheet {pdf} ({error}).")
        return 1
    print(f"Sheet: {pdf} ({time.monotonic() - started:.0f} s)")
    warnings = [f"{name}: {why}" for name, why in sorted(load.failed.items())]
    if load.list_problem:
        warnings.append(f"terrain tile list: {load.list_problem}")
    if warnings:
        warnings.insert(0, f"{len(load.failed)} terrain tile(s) missing (run comp-prep geo); "
                        "fields there count as out of reach")  # fmt: skip
    if not wind.from_data:
        warnings.append(f"headwind is only the minimum ({wind.note})")
    for warning in warnings:
        print(f"  WARNING: {warning}")
    return 1 if warnings else 0
