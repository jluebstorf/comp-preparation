"""Spec 006 AC10-AC11 data: where the fast pilots turned in past AAT areas, their typical speed,
and both in network.json (format 3). Synthetic tracks and catalogue only."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pytest

from comp_prep.catalogue.store import _SCHEMA as CATALOGUE_SCHEMA
from comp_prep.flights.igc import Track
from comp_prep.geo.geometry import destination, distance_m
from comp_prep.routes.inputs import FlightInput
from comp_prep.routes.network_file import read_network, write_network
from comp_prep.routes.run import _aat_turns
from comp_prep.routes.turns import (
    PastArea,
    PastTask,
    TurnSpot,
    flight_turns,
    parse_zone,
    read_aat_tasks,
    turn_spots,
    typical_aat_speed_kmh,
)

ORIGIN = (42.50, 13.00)


def _east(km: float, north_km: float = 0.0) -> tuple[float, float]:
    p = destination(*ORIGIN, 90.0, km * 1000) if km else ORIGIN
    return destination(*p, 0.0, north_km * 1000) if north_km else p


def _track(points: list[tuple[float, float]], t0: float = 36000.0) -> Track:
    n = len(points)
    nan = np.full(n, np.nan)
    times = t0 + 10.0 * np.arange(n, dtype=np.float64)
    return Track(date(2026, 8, 6), times, np.array([p[0] for p in points]),
                 np.array([p[1] for p in points]), nan, nan, None, None, False, 0)  # fmt: skip


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Cylinder R=20.00 km", (20000.0, None)),
        ("Cylinder R=500 m", (500.0, None)),
        # the real Rieti 2025 sector: turned in around 30 deg, so clockwise 300 -> 120
        ("R=20.00 km, Radial1=120.0°, Radial2=300.0°", (20000.0, (300.0, 120.0))),
        ("R=1.2.3 km", None),
        ("R=0 km", None),
        ("Line 10.00 km (Radius 5.00 km)", None),
        ("something else", None),
    ],
)
def test_catalogue_zone_texts_are_read(
    text: str, expected: tuple[float, tuple[float, float] | None] | None
) -> None:
    assert parse_zone(text) == expected


def _line(a_km: float, b_km: float, step_km: float = 1.0, north_km: float = 0.0
          ) -> list[tuple[float, float]]:  # fmt: skip
    n = round(abs(b_km - a_km) / step_km)
    return [_east(a_km + (b_km - a_km) * i / n, north_km) for i in range(n + 1)]


def test_turn_is_the_fix_inside_the_area_that_makes_the_longest_way() -> None:
    task = PastTask(_east(0), (PastArea(*_east(40), 15000.0, None),), _east(0))
    # out to 50 km east and back: the deepest point inside the area is the turn
    track = _track(_line(0, 50) + _line(50, 0)[1:])

    (turn,) = flight_turns(track, 36000.0, task)

    assert distance_m(*turn, *_east(50)) < 50


def test_turns_follow_the_areas_in_order_and_stop_at_a_missed_area() -> None:
    task = PastTask(_east(0), (PastArea(*_east(30), 5000.0, None),
                               PastArea(*_east(30, 40), 5000.0, None)), _east(0))  # fmt: skip
    track = _track(_line(0, 35) + _line(35, 0)[1:])  # never goes north: second area missed
    turns = flight_turns(track, 36000.0, task)
    assert len(turns) == 1 and distance_m(*turns[0], *_east(35)) < 50


def test_fixes_before_the_start_do_not_count() -> None:
    task = PastTask(_east(0), (PastArea(*_east(10), 3000.0, None),), _east(0))
    track = _track(_line(0, 12) + _line(12, 0)[1:])
    assert flight_turns(track, 1e9, task) == []


def test_sector_area_counts_only_between_its_sides() -> None:
    # sector north of the centre (315 -> 45 deg): the flight passes south of the centre only
    task = PastTask(_east(0), (PastArea(*_east(20), 10000.0, (315.0, 45.0)),), _east(0))
    track = _track(_line(0, 25, north_km=-3) + _line(25, 0, north_km=-3)[1:])
    assert flight_turns(track, 36000.0, task) == []


def test_busy_turn_places_become_spots_with_flights_and_days() -> None:
    turns = [(*_east(40, 0.5 * i), f"f{i}", f"2026-08-0{1 + i % 2}") for i in range(4)]
    turns.append((*_east(80), "lonely", "2026-08-01"))
    turns.append((*_east(40, 1.0), "f0", "2026-08-01"))  # the same flight twice counts once

    (spot,) = turn_spots(turns, 3000.0, 2)

    assert spot.name == "S1" and spot.flights == 4 and spot.days == 2
    assert distance_m(spot.lat_deg, spot.lon_deg, *_east(40, 0.9)) < 600


def _catalogue(path: Path) -> Path:
    with duckdb.connect(str(path)) as con:
        con.execute(CATALOGUE_SCHEMA)
        con.execute("INSERT INTO task_days (contest_slug, class_slug, class_name, task_number, "
                    "day, task_type) VALUES ('c', 'corsa', 'Corsa', 1, '2026-08-06', "
                    "'Assigned Area Task'), ('c', 'corsa', 'Corsa', 2, '2026-08-07', "
                    "'Racing Task')")  # fmt: skip
        points = [("start", _east(0), "Line 10.00 km (Radius 5.00 km)"),
                  ("point", _east(40), "Cylinder R=15.00 km"),
                  ("finish", _east(0), "Cylinder R=3.00 km")]  # fmt: skip
        for task in (1, 2):
            for i, (kind, at, zone) in enumerate(points):
                con.execute("INSERT INTO task_points (contest_slug, class_slug, task_number, day, "
                            "point_index, name, lat_deg, lon_deg, point_type, zone) VALUES "
                            "('c', 'corsa', ?, '2026-08-06', ?, ?, ?, ?, ?, ?)",
                            [task, i, f"P{i}", at[0], at[1], kind, zone])  # fmt: skip
        speeds = [150, 140, 130, 120, 110, 60]  # top 5: median 130
        for i, speed in enumerate(speeds):
            con.execute("INSERT INTO results (flight_id, contest_slug, class_slug, task_number, "
                        "day, status, speed_kmh, wingspan_m) VALUES (?, 'c', 'corsa', 1, "
                        "'2026-08-06', 'finished', ?, 15)", [f"f{i}", speed])  # fmt: skip
        con.execute(
            "INSERT INTO results (flight_id, contest_slug, class_slug, task_number, day, "
            "status, speed_kmh, wingspan_m) VALUES ('g', 'c', 'corsa', 2, '2026-08-07', "
            "'finished', 300, 15)"
        )  # a racing task: not an AAT speed
    return path


def test_past_aat_tasks_are_read_with_their_areas(tmp_path: Path) -> None:
    tasks = read_aat_tasks(_catalogue(tmp_path / "cat.duckdb"))
    assert list(tasks) == [("c", "corsa", 1)]
    (area,) = tasks[("c", "corsa", 1)].areas
    assert area.radius_m == 15000.0 and area.sides is None


def test_typical_aat_speed_is_the_median_of_the_days_top_five(tmp_path: Path) -> None:
    assert typical_aat_speed_kmh(_catalogue(tmp_path / "cat.duckdb")) == (130.0, 1)


def test_typical_aat_speed_needs_five_finishers(tmp_path: Path) -> None:
    path = _catalogue(tmp_path / "cat.duckdb")
    with duckdb.connect(str(path)) as con:
        con.execute("DELETE FROM results WHERE speed_kmh < 125")
    assert typical_aat_speed_kmh(path) == (None, 0)


def test_only_fast_flights_with_a_start_and_a_past_aat_give_turns() -> None:
    task = PastTask(_east(0), (PastArea(*_east(40), 15000.0, None),), _east(0))
    tasks = {("c", "corsa", 1): task}
    track = _track(_line(0, 50) + _line(50, 0)[1:])
    flight = FlightInput("f1", "x.igc", date(2026, 8, 6), None, None, fast=True,
                         start_utc_s=36000.0, tasks=[("c", "corsa", 1)])  # fmt: skip
    (turn,) = _aat_turns(flight, track, tasks)
    assert turn[2:] == ("f1", "2026-08-06")
    slow = FlightInput("f2", "x.igc", date(2026, 8, 6), None, None, fast=False,
                       start_utc_s=36000.0, tasks=[("c", "corsa", 1)])  # fmt: skip
    racing = FlightInput("f3", "x.igc", date(2026, 8, 6), None, None, fast=True,
                         start_utc_s=36000.0, tasks=[("c", "corsa", 2)])  # fmt: skip
    assert _aat_turns(slow, track, tasks) == [] and _aat_turns(racing, track, tasks) == []


def test_network_file_keeps_turn_spots_and_speed_without_flight_ids(tmp_path: Path) -> None:
    path = tmp_path / "network.json"
    spot = TurnSpot("S1", 42.51234567, 13.1, 4, 2)

    write_network(path, [], {}, [], [], [spot], (121.04, 24))

    text = path.read_text(encoding="utf-8")
    assert "f1" not in text
    network = read_network(path)
    assert network.turn_spots == [TurnSpot("S1", 42.5123, 13.1, 4, 2)]
    assert network.aat_speed_kmh == 121.0 and network.aat_speed_days == 24
    data = json.loads(text)
    data["turn_spots"][0]["lat"] = None
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="is damaged"):
        read_network(path)


def test_a_flight_with_many_turns_in_one_place_does_not_hide_real_spots() -> None:
    # one flight turned five times at A (overlapping areas); two flights turned at B
    turns = [(*_east(10, 0.1 * i), "solo", "2026-08-01") for i in range(5)]
    turns += [(*_east(60), "f1", "2026-08-02"), (*_east(60, 0.5), "f2", "2026-08-03")]
    (spot,) = turn_spots(turns, 3000.0, 2)
    assert spot.flights == 2 and distance_m(spot.lat_deg, spot.lon_deg, *_east(60, 0.25)) < 300
