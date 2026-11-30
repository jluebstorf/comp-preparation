"""``comp-prep routes``: maps from the 15 m flights (spec 005; step 1: AC1-AC3, AC7, AC8).

Routes with commit heights (AC4-AC6) follow in the next step.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import duckdb

from comp_prep.flights.igc import IgcError, Track, read_track
from comp_prep.geo.safety import StaleDatabaseError, airfields_for_flight_ends
from comp_prep.geo.terrain import Terrain, tiles_for_box
from comp_prep.routes.flight import (
    AIRFIELD_LANDING,
    ENGINE_SAVE,
    LOW_SAVE,
    OUTLANDING,
    Event,
    LowPoint,
    NoFlightInLogError,
    analyse_flight,
)
from comp_prep.routes.grid import Cell, Grid
from comp_prep.routes.inputs import ClimbRow, read_flights
from comp_prep.routes.maps import (
    clusters,
    drop_home_landings,
    home_airfields,
    low_saves,
    split_by_start,
    thermal_squares,
    traffic_squares,
)
from comp_prep.routes.output import Maps, write_csvs, write_kml
from comp_prep.routes.settings import SettingsError, read_settings

LOG_MISSING = "log file missing"
UNREADABLE_LOG = "unreadable log"
NO_FLIGHT = "no takeoff and landing in the log"
COULD_NOT_ANALYSE = "could not be analysed"
TERRAIN_MARGIN_DEG = 0.1
MAX_LEFT_OUT_SHARE = 0.20  # more flights unusable than this: stop, keep the old maps
HOME_MIN_SHARE = 0.10  # an airfield 10 % of the flights took off from is a home airfield


def open_log(inbox: Path, file: str) -> tuple[str, Track | None]:
    path = inbox / file
    if not path.resolve().is_relative_to(inbox.resolve()) or not path.is_file():
        return LOG_MISSING, None
    try:
        return "", read_track(path)
    except IgcError:
        return UNREADABLE_LOG, None


def run_routes(
    *,
    settings_path: Path,
    flights_db: Path,
    catalogue_db: Path,
    geo_db: Path,
    inbox: Path,
    terrain_dir: Path,
    out: Path,
) -> int:
    try:
        settings = read_settings(settings_path)
        airfields = airfields_for_flight_ends(geo_db)
    except (SettingsError, StaleDatabaseError) as error:
        print(f"Cannot make the maps: {error}. Old maps were left unchanged.")
        return 2
    except duckdb.Error as error:
        print(f"Cannot make the maps: the geo database cannot be read ({type(error).__name__}). "
              "Close other comp-prep runs, or run comp-prep geo again.")  # fmt: skip
        return 2
    for needed, command in ((flights_db, "flights"), (catalogue_db, "catalogue")):
        if not needed.exists():
            print(f"Cannot make the maps: {needed} does not exist; run comp-prep {command} first.")
            return 2
    try:
        flights = read_flights(flights_db, catalogue_db, settings.fast_divisor)
    except duckdb.Error as error:
        print(f"Cannot make the maps: the flight or catalogue database cannot be read "
              f"({type(error).__name__}). Close other comp-prep runs, or run comp-prep catalogue "
              "and comp-prep flights again. Old maps were left unchanged.")  # fmt: skip
        return 2
    if not flights:
        print("No 15 m flights in the flight database; run comp-prep flights first.")
        return 2
    grid = Grid.from_settings(settings)
    positions = [(c.lat_deg, c.lon_deg) for f in flights for c in f.climbs]
    terrain = Terrain(terrain_dir)
    load = None
    if positions:
        lats, lons = [p[0] for p in positions], [p[1] for p in positions]
        tiles = tiles_for_box(
            min(lats) - TERRAIN_MARGIN_DEG,
            max(lats) + TERRAIN_MARGIN_DEG,
            min(lons) - TERRAIN_MARGIN_DEG,
            max(lons) + TERRAIN_MARGIN_DEG,
        )
        load = terrain.prepare(tiles, offline=True)  # `comp-prep geo` downloads; never here

    traffic: dict[str, set[Cell]] = {}
    climbs: list[tuple[str, ClimbRow, float | None]] = []
    events: list[Event] = []
    low_points: list[LowPoint] = []
    takeoffs: list[str | None] = []
    skipped: Counter[str] = Counter()
    first_error = ""
    no_heights = no_gps_low = 0
    for flight in flights:
        problem, track = open_log(inbox, flight.file)
        if track is None:
            skipped[problem] += 1
            continue
        try:
            result = analyse_flight(flight, track, airfields, grid, settings)
        except NoFlightInLogError:
            skipped[NO_FLIGHT] += 1
            continue
        except (ValueError, ArithmeticError, IndexError) as error:
            # One odd log must not stop the maps; the type is kept so a bug shows up, and too
            # many of them stop the run below (old maps kept).
            skipped[f"{COULD_NOT_ANALYSE} ({type(error).__name__})"] += 1
            first_error = first_error or f"{type(error).__name__}: {error}"
            continue
        traffic[flight.flight_id] = result.traffic
        climbs.extend(
            (flight.flight_id, c, flight.start_utc_s) for c in result.climbs_after_release
        )
        events.extend(result.events)
        takeoffs.append(result.takeoff_airfield)
        low_points.extend(result.low_points)
        no_heights += not result.heights_used
        no_gps_low += result.low_points_without_gps

    left_out = sum(skipped.values())
    if not traffic or left_out > MAX_LEFT_OUT_SHARE * len(flights):
        print(
            f"Cannot make the maps: {left_out} of {len(flights)} 15 m flights could not be "
            "used, so the danger map would be incomplete. Old maps were left unchanged."
        )
        for reason, count in sorted(skipped.items()):
            print(f"    - {count}: {reason}")
        if first_error:
            print(f"    First error: {first_error} (please report this message)")
        return 1

    home = home_airfields(takeoffs, HOME_MIN_SHARE)
    events = drop_home_landings(events, home)
    on_task, before = split_by_start(climbs)
    lows = low_saves(low_points, terrain, airfields, settings)
    found, single = clusters(events + lows.events, settings.cluster_m)
    fast = {f.flight_id for f in flights if f.fast}
    kinds = Counter(e.kind for e in events + lows.events)
    n_glides = sum(len(f.glides) for f in flights if f.flight_id in traffic)
    lines = [
        f"Flights: {len(flights)} 15 m flights, {len(traffic)} analysed "
        f"({sum(f.fast for f in flights)} fast, {sum(f.finished for f in flights)} finished)",
        *(f"  - {count} left out: {reason}" for reason, count in sorted(skipped.items())),
        f"Climbs of {settings.min_climb_gain_m:.0f} m or more: {len(on_task)} after the start, "
        f"{len(before)} before the start; glides: {n_glides}",
        f"Outlandings: {kinds[OUTLANDING]} in a field, {kinds[ENGINE_SAVE]} engine save(s); "
        f"{kinds[AIRFIELD_LANDING]} landed at another airfield; low saves: {kinds[LOW_SAVE]}",
    ]
    if no_heights:
        lines.append(
            f"  - {no_heights} flight(s) without trusted heights (altitude not checked "
            "or GPS datum unknown): their low points are not judged, tops unknown"
        )
    if no_gps_low:
        lines.append(f"  - {no_gps_low} low point(s) not judged: no GPS height in the log there")
    if lows.faulty_gps:
        lines.append(f"  - {lows.faulty_gps} low point(s) not judged: GPS height far below the "
                     "ground (faulty log)")  # fmt: skip
    if lows.terrain_unknown:
        lines.append(f"  - {lows.terrain_unknown} low point(s) not judged: terrain unknown "
                     "(run comp-prep geo to download the missing tiles)")  # fmt: skip
    if load is not None and load.failed:
        lines.append(f"  - {len(load.failed)} terrain tile(s) missing: run comp-prep geo")
    lines.append(f"Danger clusters (within {settings.cluster_m / 1000:g} km): {len(found)}; "
                 f"single events: {len(single)}")  # fmt: skip
    maps = Maps(
        traffic=traffic_squares(traffic, fast, settings.min_flights_shown),
        thermals=thermal_squares(on_task, grid, settings.weak_below_flights),
        thermals_before_start=thermal_squares(before, grid, settings.weak_below_flights),
        clusters=found,
        single_events=single,
        notes=list(lines),
    )
    on_map = sum(t.flights >= settings.traffic_map_min_flights for t in maps.traffic)
    dots = sum(t.flights >= settings.thermal_map_min_flights for t in maps.thermals)
    lines.append(f"Squares: traffic {len(maps.traffic)} listed, {on_map} on the map "
                 f"({settings.traffic_map_min_flights}+ flights); thermals {len(maps.thermals)} "
                 f"listed, {dots} dots ({settings.thermal_map_min_flights}+ flights), "
                 f"+{len(maps.thermals_before_start)} before the start")  # fmt: skip
    try:
        out.mkdir(parents=True, exist_ok=True)
        write_kml(maps, grid, out / "routes.kml", traffic_min=settings.traffic_map_min_flights,
                  thermal_min=settings.thermal_map_min_flights,
                  quiet_min=settings.traffic_map_quiet_min_flights)  # fmt: skip
        write_csvs(maps, grid, out)
        (out / "summary.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError as error:
        print(f"Could not write the maps to {out} ({error}); the files there may be mixed old "
              "and new: run the command again.")  # fmt: skip
        return 1

    print("Maps from the 15 m flights (heights: GPS above sea level)")
    for line in lines:
        print(f"  {line}")
    print("  Routes: not yet (next step of spec 005)")
    if load is not None and load.list_problem:
        print(f"  Terrain tile list: {load.list_problem}")
    print(
        f"Maps for Google Earth: {out / 'routes.kml'}; tables: {out / 'traffic.csv'}, "
        f"{out / 'thermals.csv'}, {out / 'danger.csv'}; what was left out: {out / 'summary.txt'}"
    )
    # Flights without trusted heights do not make the run incomplete: that is a lasting property
    # of their logs (ADR-0011), counted and written into the maps, not something a rerun fixes.
    incomplete = (
        bool(skipped)
        or lows.terrain_unknown > 0
        or lows.faulty_gps > 0
        or no_gps_low > 0
        or bool(load and load.failed)
    )
    return 1 if incomplete else 0
