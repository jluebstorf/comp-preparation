"""``comp-prep task <file>``: route options and critical heights for the day's task (spec 006)."""

from __future__ import annotations

import re
import time
from pathlib import Path

import duckdb

from comp_prep.cards.polar import Polar, PolarError
from comp_prep.cards.settings import SettingsError, read_settings
from comp_prep.cards.wind import headwind
from comp_prep.geo.cup import CupError, turnpoint_names
from comp_prep.geo.safety import StaleDatabaseError, landables_for_safety
from comp_prep.geo.terrain import Terrain, tiles_for_box
from comp_prep.routes.network_file import NetworkFileError, read_network
from comp_prep.task.critical import critical_points
from comp_prep.task.model import Task, TaskFileError
from comp_prep.task.planner import Planner
from comp_prep.task.tskfile import read_task

TERRAIN_MARGIN_DEG = 0.3
AAT_LATER = (
    "This is an assigned area task (AAT). AAT comes with step 2 of the task kneeboard; this "
    "version plans racing tasks only. No sheet was written."
)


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
    for warning in task.warnings:
        print(f"  WARNING: {warning}")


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
) -> int:
    started = time.monotonic()
    try:
        task = read_task(task_file)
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
        print(AAT_LATER)
        return 2
    try:
        network = read_network(network_path)
    except NetworkFileError as error:
        print(f"Cannot plan: {error}.")
        return 2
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
    planner = Planner(task, network, fields, ratio=glide.ratio, terrain=terrain, safety=safety)
    options = planner.options()
    if not options:
        print("No way around the task was found (turnpoints more than "
              f"{planner.settings.max_gap_km:.0f} km from every climb area?). No sheet was "
              "written.")  # fmt: skip
        return 1
    assumptions = " ".join(safety.lines()) + (
        f" Headwind used: {wind.note}; glide ratio over the ground {glide.ratio:.1f}."
    )
    print(f"Route options ({len(options)}):")
    for n, option in enumerate(options, 1):
        print(f"  Option {n} ({option.role}): {option.label}, {option.length_m / 1000:.0f} km, "
              f"{option.known_share * 100:.0f} % on known routes")  # fmt: skip
        for point in critical_points(option):
            print(f"    - {point.where}: {point.what}"
                  + (f" {point.height_text}" if point.height_text else "")
                  + (f" ({point.note})" if point.note else ""))  # fmt: skip
        for place, reason in option.reasons:
            print(f"    ! {place}: {reason}")
    from comp_prep.task.sheet import write_sheet

    out.mkdir(parents=True, exist_ok=True)
    pdf = out / f"{safe_name(task.name)}.pdf"
    try:
        write_sheet(pdf, task, options, network, fields, terrain, assumptions)
    except OSError as error:
        print(f"Could not write the sheet {pdf} ({error}).")
        return 1
    print(f"Sheet: {pdf} ({time.monotonic() - started:.0f} s)")
    if load.failed:
        print(f"  WARNING: {len(load.failed)} terrain tile(s) missing: run comp-prep geo")
        return 1
    if not wind.from_data:
        print(f"  WARNING: headwind is only the minimum ({wind.note})")
        return 1
    return 0
