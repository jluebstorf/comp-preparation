"""Spec 005 step 1 (maps): one flight's contribution and `comp-prep routes` end to end.

Simulated flights only (igc_fixtures.Sim); no real logs, names or competition numbers.
"""

from __future__ import annotations

import csv
import dataclasses
import math
from datetime import date
from pathlib import Path

import duckdb
import pytest
from geo_fixtures import FakeHost, tile_bytes
from igc_fixtures import LAT0, LON0, Sim

from comp_prep.catalogue.store import _SCHEMA as CATALOGUE_SCHEMA
from comp_prep.cli import main
from comp_prep.flights.igc import Track, read_track
from comp_prep.flights.store import _SCHEMA as FLIGHTS_SCHEMA
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import AirfieldPosition, airfields_for_flight_ends, file_sha256
from comp_prep.geo.store import _SCHEMA as GEO_SCHEMA
from comp_prep.geo.terrain import Terrain
from comp_prep.routes.flight import (
    AIRFIELD_LANDING,
    ENGINE_SAVE,
    OUTLANDING,
    NoFlightInLogError,
    analyse_flight,
)
from comp_prep.routes.grid import Grid
from comp_prep.routes.inputs import ClimbRow, EngineRow, FlightInput, read_flights
from comp_prep.routes.output import unknown_icons, used_styles_are_defined
from comp_prep.routes.run import run_routes
from comp_prep.routes.settings import Settings, read_settings

ROOT = Path(__file__).resolve().parents[2]
DAY = date(2026, 8, 15)
RIETI = AirfieldPosition("RIETI", LAT0, LON0)


def _settings(**changes: object) -> Settings:
    return dataclasses.replace(read_settings(ROOT / "routes" / "settings.toml"), **changes)  # type: ignore[arg-type]


@dataclasses.dataclass
class Built:
    """A simulated flight and the phase times the flight database would hold (UTC s)."""

    track: Track
    glides: list[tuple[float, float]]
    climb: tuple[float, float]  # (start, end) of the one thermal
    climb_start_alt_m: float
    landing: tuple[float, float]


def _build(tmp_path: Path, name: str = "f") -> Built:
    """Tow from Rieti, glide 24 km, one 600 m thermal, glide 24 km, land in a field."""
    sim = Sim().ground(60).tow(300)
    g1 = (float(sim.t), 0.0)
    sim.glide(600)
    glide1 = (g1[0], float(sim.t))
    climb_start, climb_alt = float(sim.t), sim.alt
    sim.circle(300, 2.0)
    climb = (climb_start, float(sim.t))
    g2 = float(sim.t)
    sim.glide(600)
    glide2 = (g2, float(sim.t))
    sim.land()
    path = tmp_path / f"{name}.igc"
    path.write_text(sim.igc(), encoding="latin-1")
    landing = (sim.rows[-1][1], sim.rows[-1][2])
    return Built(read_track(path), [glide1, glide2], climb, climb_alt, landing)


def _flight(built: Built, **kw: object) -> FlightInput:
    values: dict[str, object] = {
        "flight_id": "c|1|X", "file": "c/f.igc", "day": DAY, "qnh_hpa": 1014.0,
        "release_utc_s": built.glides[0][0], "finished": False, "fast": False,
        "start_utc_s": built.glides[0][0],
        "climbs": [ClimbRow(built.climb[0], built.climb[1], built.landing[0], built.landing[1],
                            600.0, 2.0, 2000.0, 14.0)],
        "glides": built.glides,
    }  # fmt: skip
    values.update(kw)
    return FlightInput(**values)  # type: ignore[arg-type]


def _grid() -> Grid:
    return Grid.from_settings(_settings())


# --- one flight --------------------------------------------------------------------------------


def test_flight_that_did_not_finish_and_ends_away_from_airfields_is_an_outlanding(
    tmp_path: Path,
) -> None:
    built = _build(tmp_path)
    result = analyse_flight(_flight(built), built.track, [RIETI], _grid(), _settings())
    (event,) = result.events
    assert event.kind == OUTLANDING and event.day == DAY
    assert distance_m(event.lat_deg, event.lon_deg, *built.landing) < 100
    assert event.detail == "last climb ended at 2000 m, near the landing"
    assert result.takeoff_airfield == "RIETI"


def test_finished_flight_has_no_end_of_flight_event(tmp_path: Path) -> None:
    built = _build(tmp_path)
    result = analyse_flight(_flight(built, finished=True), built.track, [RIETI], _grid(),
                            _settings())  # fmt: skip
    assert result.events == []


def test_landing_near_another_airfield_is_landed_at_an_airfield(tmp_path: Path) -> None:
    built = _build(tmp_path)
    other = AirfieldPosition("OTHER", built.landing[0] + 0.015, built.landing[1])  # ~1.7 km
    result = analyse_flight(_flight(built), built.track, [RIETI, other], _grid(), _settings())
    (event,) = result.events
    assert event.kind == AIRFIELD_LANDING and event.place == "OTHER"


def test_landing_back_at_the_takeoff_airfield_is_no_event(tmp_path: Path) -> None:
    built = _build(tmp_path)
    # A 100 km radius puts both takeoff and landing "at" Rieti.
    result = analyse_flight(_flight(built), built.track, [RIETI], _grid(),
                            _settings(airfield_radius_m=100_000.0))  # fmt: skip
    assert result.events == []


def test_log_without_takeoff_and_landing_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "g.igc"
    path.write_text(Sim().ground(400).igc(), encoding="latin-1")
    built = _build(tmp_path)
    with pytest.raises(NoFlightInLogError):
        analyse_flight(_flight(built), read_track(path), [RIETI], _grid(), _settings())


def test_engine_saves_count_after_the_start_and_restarts_are_one_save(tmp_path: Path) -> None:
    built = _build(tmp_path)
    s1, s2 = built.glides[1]
    engine = [
        EngineRow(built.glides[0][0] - 60, built.glides[0][0] - 1, 500, 800),  # before the start
        EngineRow(s1 + 10, s1 + 100, 1000, 1200),  # counts
        EngineRow(s1 + 400, s1 + 500, 1100, 1300),  # 5 min later: the same save
        EngineRow(s2 - 200, s2 - 170, 900, 1000),  # 30 s: too short
    ]
    result = analyse_flight(_flight(built, finished=True, engine=engine), built.track, [RIETI],
                            _grid(), _settings())  # fmt: skip
    (event,) = result.events
    assert event.kind == ENGINE_SAVE and event.detail == "engine for 2 min, +200 m"
    i = int(abs(built.track.t_s - (s1 + 10)).argmin())
    assert (event.lat_deg, event.lon_deg) == (built.track.lat_deg[i], built.track.lon_deg[i])


def test_engine_signal_with_little_height_gain_is_no_save(tmp_path: Path) -> None:
    built = _build(tmp_path)
    s1 = built.glides[1][0]
    engine = [EngineRow(s1 + 10, s1 + 200, 1000, 1040)]
    result = analyse_flight(_flight(built, finished=True, engine=engine), built.track, [RIETI],
                            _grid(), _settings())  # fmt: skip
    assert result.events == []


def test_traffic_uses_only_gliding_after_the_pilots_start(tmp_path: Path) -> None:
    built = _build(tmp_path)
    grid = _grid()
    from_release = analyse_flight(_flight(built), built.track, [RIETI], grid, _settings())
    after_climb = analyse_flight(_flight(built, start_utc_s=built.climb[0]), built.track,
                                 [RIETI], grid, _settings())  # fmt: skip
    assert 20 <= len(after_climb.traffic) < len(from_release.traffic)
    t = built.track.t_s
    first_glide = (t >= built.glides[0][0]) & (t <= built.glides[0][1])
    early = grid.cells(built.track.lat_deg[first_glide][:60], built.track.lon_deg[first_glide][:60])
    assert early <= from_release.traffic and not early & after_climb.traffic
    no_glides = analyse_flight(_flight(built, glides=[]), built.track, [RIETI], grid,
                               _settings())  # fmt: skip
    assert no_glides.traffic == set()  # circling, towing and the landing roll never count


def test_low_point_is_the_lowest_gps_height_just_before_the_climb(tmp_path: Path) -> None:
    built = _build(tmp_path)
    result = analyse_flight(_flight(built), built.track, [RIETI], _grid(), _settings())
    (low,) = result.low_points
    assert low.gps_m_msl == pytest.approx(built.climb_start_alt_m, abs=10)
    assert low.climb_gain_m == 600.0 and low.climb_minutes == 5.0


def test_flight_without_checked_altitude_gives_no_heights(tmp_path: Path) -> None:
    built = _build(tmp_path)
    result = analyse_flight(_flight(built, altitude_checked=False), built.track, [RIETI],
                            _grid(), _settings())  # fmt: skip
    assert not result.heights_used and result.low_points == []
    assert [math.isnan(c.top_gps_m) for c in result.climbs_after_release] == [True]
    (event,) = result.events  # positions still count
    assert event.kind == OUTLANDING and "unknown height" in event.detail


def test_log_without_gps_datum_gives_no_heights(tmp_path: Path) -> None:
    # Datum not stated and no pressure height to compare with on the ground: ADR-0011.
    built = _build(tmp_path)
    pressure = built.track.alt_pressure_m.copy()
    pressure[:] = float("nan")
    track = dataclasses.replace(built.track, gps_datum_declared=False, alt_pressure_m=pressure)
    result = analyse_flight(_flight(built), track, [RIETI], _grid(), _settings())
    assert not result.heights_used and result.low_points == []


def test_low_point_without_gps_height_is_counted_not_dropped(tmp_path: Path) -> None:
    built = _build(tmp_path)
    track = built.track
    t = track.t_s
    window = (t >= built.climb[0] - 200) & (t <= built.climb[0] + 100)
    gps = track.alt_gps_m.copy()
    gps[window] = float("nan")
    no_gps = dataclasses.replace(track, alt_gps_m=gps)
    result = analyse_flight(_flight(built), no_gps, [RIETI], _grid(), _settings())
    assert result.low_points == [] and result.low_points_without_gps == 1


def test_small_climbs_and_climbs_before_release_are_left_out(tmp_path: Path) -> None:
    built = _build(tmp_path)
    small = ClimbRow(built.climb[0], built.climb[1], 42.0, 13.0, 150.0, 1.0, 1500.0, 14.0)
    early = ClimbRow(built.glides[0][0] - 200, built.glides[0][0] - 100, 42.0, 13.0, 400.0,
                     2.0, 1500.0, 12.0)  # fmt: skip
    result = analyse_flight(_flight(built, climbs=[small, early]), built.track, [RIETI],
                            _grid(), _settings())  # fmt: skip
    assert result.climbs_after_release == [] and result.low_points == []


# --- comp-prep routes end to end ---------------------------------------------------------------


def _databases(
    tmp_path: Path, built: Built, n: int = 3, *, two_classes: bool = False, wind: bool = True
) -> tuple[Path, Path, Path, Path, Path]:
    """``n`` copies of the simulated flight: the first did not finish, the others finished
    (speeds 100, 120, ...). ``two_classes``: the first is also scored in a second class, where
    it finished with an earlier start."""
    inbox = tmp_path / "inbox"
    (inbox / "c").mkdir(parents=True)
    log = (tmp_path / "f.igc").read_text(encoding="latin-1")
    flights_db, catalogue_db, geo_db = (tmp_path / n for n in ("f.duckdb", "c.duckdb", "g.duckdb"))
    with duckdb.connect(str(flights_db)) as con:
        con.execute(FLIGHTS_SCHEMA)
        if wind:
            con.execute("INSERT INTO day_wind (day, band_low_m, window_start_local_h, wind_kmh, "
                        "weak) VALUES (?, 1500, 14, 20.0, false)", [DAY])  # fmt: skip
        for i in range(n):
            fid, file = f"c|{i}|X{i}", f"c/f{i}.igc"
            (inbox / file).write_text(log, encoding="latin-1")
            con.execute("INSERT INTO flights (flight_id, file, day, wingspan_m, qnh_hpa, "
                        "release_local_h, reliable, altitude_uncertain) "
                        "VALUES (?, ?, ?, 15, 1014, ?, true, false)",
                        [fid, file, DAY, built.glides[0][0] / 3600 + 2])  # fmt: skip
            con.execute("INSERT INTO climbs (flight_id, start_utc_s, end_utc_s, lat_deg, lon_deg, "
                        "gain_m, climb_mps, top_gps_m, start_local_h) VALUES "
                        "(?, ?, ?, ?, ?, 600, 2.0, 2000, 14.0)",
                        [fid, *built.climb, *built.landing])  # fmt: skip
            for start, end in built.glides:
                con.execute("INSERT INTO glides (flight_id, start_utc_s, end_utc_s) "
                            "VALUES (?, ?, ?)", [fid, start, end])  # fmt: skip
    with duckdb.connect(str(catalogue_db)) as con:
        con.execute(CATALOGUE_SCHEMA)
        rows: list[tuple[str, str, float | None, str]] = [
            ("corsa", "not_finished", None, "13:20:00")
        ]
        rows += [("corsa", "finished", 80.0 + 20 * i, "13:20:00") for i in range(1, n)]
        for i, (class_slug, status, speed, start_time) in enumerate(rows):
            con.execute("INSERT INTO results (flight_id, class_slug, day, status, pilot, cn, "
                        "speed_kmh, start_time) VALUES (?, ?, ?, ?, 'Secret Name', 'ZZ9', ?, ?)",
                        [f"c|{i}|X{i}", class_slug, DAY, status, speed, start_time])  # fmt: skip
        if two_classes:
            con.execute("INSERT INTO results (flight_id, class_slug, day, status, speed_kmh, "
                        "start_time) VALUES ('c|0|X0', 'unificata', ?, 'finished', 90, "
                        "'13:05:00')", [DAY])  # fmt: skip
    checked = tmp_path / "checked.csv"
    checked.write_text("name,checked\nFIELD,yes\n", encoding="utf-8")
    with duckdb.connect(str(geo_db)) as con:
        con.execute(GEO_SCHEMA)
        con.execute("INSERT INTO sources VALUES ('checked list', ?, ?)",
                    [str(checked), file_sha256(checked)])  # fmt: skip
        con.execute("INSERT INTO waypoints (name, kind, landable, lat_deg, lon_deg, "
                    "finding_kinds, source) VALUES ('RIETI', 'airfield (grass)', true, ?, ?, "
                    "[], 'organisers'), ('FAR', 'airfield (grass)', true, 10.0, 10.0, "
                    "['impossible position'], 'organisers'), ('FIELD', 'outlanding field', "
                    "true, ?, ?, [], 'organisers')",
                    [LAT0, LON0, *built.landing])  # fmt: skip
    terrain_dir = tmp_path / "terrain"
    Terrain(terrain_dir).prepare(
        [(42, 12)], offline=False, fetch=FakeHost({(42, 12): tile_bytes(42, 12)}), pause_s=0
    )
    return flights_db, catalogue_db, geo_db, inbox, terrain_dir


def test_airfields_for_flight_ends_leave_out_fields_and_impossible_positions(
    tmp_path: Path,
) -> None:
    built = _build(tmp_path)
    _, _, geo_db, _, _ = _databases(tmp_path, built)
    assert [a.name for a in airfields_for_flight_ends(geo_db)] == ["RIETI"]


def test_routes_command_writes_the_maps_without_names_or_flight_ids(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(tmp_path, built)
    out = tmp_path / "routes"
    settings = tmp_path / "s.toml"
    settings.write_text((ROOT / "routes" / "settings.toml").read_text(encoding="utf-8")
                        .replace("min_flights_shown = 3", "min_flights_shown = 1"),
                        encoding="utf-8")  # fmt: skip

    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=tmp_path / "checked.csv",
        settings_path=settings, flights_db=flights_db, catalogue_db=catalogue_db,
                      geo_db=geo_db, inbox=inbox, terrain_dir=terrain_dir, out=out)  # fmt: skip

    printed = capsys.readouterr().out
    assert code == 0, printed
    assert "Flights: 3 15 m flights, 3 analysed (1 fast, 2 finished)" in printed
    assert "Outlandings: 1 in a field, 0 engine save(s); 0 landed at another airfield" in printed
    assert "Routes: 0 between" in printed  # one climb per flight: no glide from climb to climb
    files = {p.name: p.read_text(encoding="utf-8") for p in out.iterdir()}
    assert set(files) == {
        "routes.kml", "traffic.csv", "thermals.csv", "danger.csv", "summary.txt", "routes.csv",
        "network.json",
    }  # fmt: skip
    assert files["routes.csv"].startswith("route,from_area,to_area")
    for text in [*files.values(), printed]:
        assert "Secret Name" not in text and "ZZ9" not in text and "c|0|X0" not in text
        assert "f0.igc" not in text
    assert (
        "outlanding" in files["danger.csv"]
        and "Danger: outlandings (field landings and engine saves) - 1" in files["routes.kml"]
    )
    assert ",3,1\n" in files["traffic.csv"]  # 3 flights, 1 fast in some square
    assert files["thermals.csv"].count("after start") == 1  # one square, the 3 climbs
    assert "An empty area means no recorded event, not a safe area" in files["routes.kml"]
    assert "Flights: 3 15 m flights, 3 analysed" in files["summary.txt"]


def test_flight_scored_in_two_classes_counts_once_finished_with_its_earliest_start(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(
        tmp_path, built, two_classes=True
    )
    flights = read_flights(flights_db, catalogue_db, 3)
    first = next(f for f in flights if f.flight_id == "c|0|X0")
    assert len(flights) == 3 and first.finished and first.fast  # alone (fastest) in its 2nd class
    assert first.start_utc_s == 11 * 3600 + 5 * 60  # 13:05 local, the earlier of the two

    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=tmp_path / "checked.csv",
        settings_path=ROOT / "routes" / "settings.toml", flights_db=flights_db,
                      catalogue_db=catalogue_db, geo_db=geo_db, inbox=inbox,
                      terrain_dir=terrain_dir, out=tmp_path / "routes")  # fmt: skip

    printed = capsys.readouterr().out
    assert code == 0, printed
    assert "3 analysed (2 fast, 3 finished)" in printed
    assert "Outlandings: 0 in a field" in printed  # it finished in one class: no outlanding


def test_routes_command_reports_missing_logs_and_exits_with_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(tmp_path, built, n=6)
    (inbox / "c" / "f1.igc").unlink()
    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=tmp_path / "checked.csv",
        settings_path=ROOT / "routes" / "settings.toml", flights_db=flights_db,
                      catalogue_db=catalogue_db, geo_db=geo_db, inbox=inbox,
                      terrain_dir=terrain_dir, out=tmp_path / "routes")  # fmt: skip
    assert code == 1
    assert "1 left out: log file missing" in capsys.readouterr().out
    assert "1 left out: log file missing" in (tmp_path / "routes" / "summary.txt").read_text()


def test_too_many_unusable_flights_stop_the_run_and_keep_the_old_maps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(tmp_path, built)
    out = tmp_path / "routes"
    out.mkdir()
    (out / "routes.kml").write_text("old", encoding="utf-8")
    (inbox / "c" / "f1.igc").unlink()  # 1 of 3: more than 20 %

    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=tmp_path / "checked.csv",
        settings_path=ROOT / "routes" / "settings.toml", flights_db=flights_db,
                      catalogue_db=catalogue_db, geo_db=geo_db, inbox=inbox,
                      terrain_dir=terrain_dir, out=out)  # fmt: skip

    printed = capsys.readouterr().out
    assert code == 1
    assert "1 of 3 15 m flights could not be used" in printed and "Old maps were left" in printed
    assert (out / "routes.kml").read_text(encoding="utf-8") == "old"


def test_routes_command_stops_clearly_without_databases(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(tmp_path, built)
    kwargs = {"safety_settings_path": ROOT / "sections" / "assumptions.toml",
              "checked_path": tmp_path / "checked.csv",
              "settings_path": ROOT / "routes" / "settings.toml", "flights_db": flights_db,
              "catalogue_db": catalogue_db, "geo_db": geo_db, "inbox": inbox,
              "terrain_dir": terrain_dir, "out": tmp_path / "routes"}  # fmt: skip
    assert run_routes(**{**kwargs, "flights_db": tmp_path / "none.duckdb"}) == 2
    assert "run comp-prep flights first" in capsys.readouterr().out
    assert run_routes(**{**kwargs, "geo_db": tmp_path / "none.duckdb"}) == 2
    assert "run `comp-prep geo` first" in capsys.readouterr().out
    assert run_routes(**{**kwargs, "settings_path": tmp_path / "none.toml"}) == 2
    assert not (tmp_path / "routes").exists()


def test_routes_command_refuses_to_write_outside_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["routes", "--out", str(tmp_path / "elsewhere")]) == 2
    assert main(["routes", "--out", "data/inbox/x"]) == 2
    assert "Refusing to write outside data/" in capsys.readouterr().out


def test_routes_without_wind_data_warn_and_exit_with_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(tmp_path, built, wind=False)
    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=tmp_path / "checked.csv",
        settings_path=ROOT / "routes" / "settings.toml",
        flights_db=flights_db,
        catalogue_db=catalogue_db,
        geo_db=geo_db,
        inbox=inbox,
        terrain_dir=terrain_dir,
        out=tmp_path / "routes",
    )
    assert code == 1
    assert "WARNING: headwind is only the minimum" in capsys.readouterr().out


def test_routes_refuse_a_changed_checked_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    built = _build(tmp_path)
    flights_db, catalogue_db, geo_db, inbox, terrain_dir = _databases(tmp_path, built)
    (tmp_path / "checked.csv").write_text("name,checked\nFIELD,no\n", encoding="utf-8")
    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=tmp_path / "checked.csv",
        settings_path=ROOT / "routes" / "settings.toml",
        flights_db=flights_db,
        catalogue_db=catalogue_db,
        geo_db=geo_db,
        inbox=inbox,
        terrain_dir=terrain_dir,
        out=tmp_path / "routes",
    )
    assert code == 2
    assert "changed since the last run" in capsys.readouterr().out


def test_routes_command_finds_a_route_with_a_commit_height(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Five simulated flights on three days: tow, thermal 1, 24 km glide, thermal 2, glide, land.
    sim = Sim().ground(60).tow(300)
    c1 = (float(sim.t), sim.rows[-1][1], sim.rows[-1][2])
    sim.circle(300, 2.0)
    c1_end = float(sim.t)
    sim.glide(600)
    c2 = (float(sim.t), sim.rows[-1][1], sim.rows[-1][2])
    sim.circle(300, 2.0)
    c2_end = float(sim.t)
    sim.glide(300).land()
    log = sim.igc()
    landing = (sim.rows[-1][1], sim.rows[-1][2])
    inbox = tmp_path / "inbox"
    (inbox / "c").mkdir(parents=True)
    flights_db, catalogue_db, geo_db = (tmp_path / n for n in ("f.duckdb", "c.duckdb", "g.duckdb"))
    days = [DAY, DAY, date(2026, 8, 16), date(2026, 8, 17), date(2026, 8, 17)]
    with duckdb.connect(str(flights_db)) as con:
        con.execute(FLIGHTS_SCHEMA)
        con.execute("INSERT INTO day_wind (day, band_low_m, window_start_local_h, wind_kmh, "
                    "weak) VALUES (?, 1500, 14, 20.0, false)", [DAY])  # fmt: skip
        for i, day in enumerate(days):
            fid, file = f"c|{i}|R{i}", f"c/r{i}.igc"
            (inbox / file).write_text(log, encoding="latin-1")
            con.execute("INSERT INTO flights (flight_id, file, day, wingspan_m, qnh_hpa, "
                        "release_local_h, reliable, altitude_uncertain) "
                        "VALUES (?, ?, ?, 15, 1014, ?, true, false)",
                        [fid, file, day, c1[0] / 3600 + 2 - 0.05])  # fmt: skip
            for start, end, lat, lon in ((c1[0], c1_end, c1[1], c1[2]),
                                         (c2[0], c2_end, c2[1], c2[2])):  # fmt: skip
                con.execute("INSERT INTO climbs (flight_id, start_utc_s, end_utc_s, lat_deg, "
                            "lon_deg, gain_m, climb_mps, top_gps_m, start_local_h) VALUES "
                            "(?, ?, ?, ?, ?, 600, 2.0, 2000, 14.0)",
                            [fid, start, end, lat, lon])  # fmt: skip
            con.execute("INSERT INTO glides (flight_id, start_utc_s, end_utc_s) VALUES (?, ?, ?)",
                        [fid, c1_end, c2[0]])  # fmt: skip
    with duckdb.connect(str(catalogue_db)) as con:
        con.execute(CATALOGUE_SCHEMA)
        for i, day in enumerate(days):
            con.execute("INSERT INTO results (flight_id, class_slug, day, status, speed_kmh, "
                        "start_time) VALUES (?, 'corsa', ?, 'finished', ?, '13:20:00')",
                        [f"c|{i}|R{i}", day, 100.0 + i])  # fmt: skip
    checked = tmp_path / "checked.csv"
    checked.write_text("name,checked\nFIELD,yes\n", encoding="utf-8")
    with duckdb.connect(str(geo_db)) as con:
        con.execute(GEO_SCHEMA)
        con.execute("INSERT INTO sources VALUES ('checked list', ?, ?)",
                    [str(checked), file_sha256(checked)])  # fmt: skip
        con.execute("INSERT INTO waypoints (name, code, kind, landable, lat_deg, lon_deg, "
                    "elevation_m, terrain_m, finding_kinds, findings, source, checked) VALUES "
                    "('RIETI', 'RIETI', 'airfield (grass)', true, ?, ?, 390, NULL, [], [], "
                    "'organisers', NULL), ('FIELD', 'FIELD', 'outlanding field', true, ?, ?, "
                    "400, 400, [], [], 'organisers', 'yes')", [LAT0, LON0, *landing])  # fmt: skip
    terrain_dir = tmp_path / "terrain"
    tiles = [(41, 12), (41, 13), (42, 12), (42, 13)]
    Terrain(terrain_dir).prepare(
        tiles, offline=False, fetch=FakeHost({t: tile_bytes(*t) for t in tiles}), pause_s=0
    )

    code = run_routes(
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        checked_path=checked,
        settings_path=ROOT / "routes" / "settings.toml",
        flights_db=flights_db,
        catalogue_db=catalogue_db,
        geo_db=geo_db,
        inbox=inbox,
        terrain_dir=terrain_dir,
        out=tmp_path / "routes",
    )

    printed = capsys.readouterr().out
    assert code == 0, printed
    assert "Routes: 1 between 2 climb areas (5 glides from climb to climb)" in printed
    (row,) = list(csv.DictReader((tmp_path / "routes" / "routes.csv").open(encoding="utf-8")))
    assert row["route"] == "R1" and row["flights"] == "5" and row["days"] == "3"
    assert row["commit_field"] == "FIELD" and int(row["commit_m_msl_gps"]) % 10 == 0
    # Flat 400 m terrain, glide ratio from the degraded LS3 polar in a 20 km/h headwind: the
    # arrival term decides, so the commit height is at least field + 300 m arrival + 30 m GPS.
    assert int(row["commit_m_msl_gps"]) > 730 and row["limited_by"] == "arrival"
    kml = (tmp_path / "routes" / "routes.kml").read_text(encoding="utf-8")
    assert "R1" in kml and used_styles_are_defined(kml) == set() and unknown_icons(kml) == set()
