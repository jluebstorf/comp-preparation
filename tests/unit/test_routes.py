"""Spec 005 step 1 (maps): settings, grid, valley floor, fast pilots and the map aggregation.

Synthetic data only.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from comp_prep.geo.geometry import destination, distance_m
from comp_prep.geo.safety import AirfieldPosition
from comp_prep.routes.flight import (
    AIRFIELD_LANDING,
    ENGINE_SAVE,
    LOW_SAVE,
    OUTLANDING,
    Event,
    LowPoint,
)
from comp_prep.routes.grid import Grid
from comp_prep.routes.inputs import ClimbRow, fast_flights, local_text_to_utc_s
from comp_prep.routes.maps import (
    ThermalSquare,
    TrafficSquare,
    clusters,
    drop_home_landings,
    home_airfields,
    low_saves,
    split_by_start,
    thermal_squares,
    traffic_squares,
)
from comp_prep.routes.output import Maps, write_csvs, write_kml
from comp_prep.routes.settings import Settings, SettingsError, read_settings
from comp_prep.routes.terrain_floor import FloatArray, valley_floor_m

ROOT = Path(__file__).resolve().parents[2]
DAY = date(2026, 8, 15)
P = (42.60, 13.20)  # an open position, far from the test airfield
AIRFIELD = AirfieldPosition("HOME", 42.40, 12.85)


def _settings() -> Settings:
    return read_settings(ROOT / "routes" / "settings.toml")


class Slope:
    """Terrain: 1500 m everywhere, except a valley at 500 m from 1.5 km east of ``P``."""

    def __init__(self, valley_east_m: float = 1500.0, unknown_east_m: float | None = None):
        self.valley_lon = destination(*P, 90.0, valley_east_m)[1]
        self.unknown_lon = (
            None if unknown_east_m is None else destination(*P, 90.0, unknown_east_m)[1]
        )

    def heights_m(self, lats: FloatArray, lons: FloatArray) -> FloatArray:
        out = np.where(lons >= self.valley_lon, 500.0, 1500.0)
        if self.unknown_lon is not None:
            out = np.where(lons >= self.unknown_lon, np.nan, out)
        return out


class Flat:
    """Terrain at 500 m everywhere."""

    def heights_m(self, lats: FloatArray, lons: FloatArray) -> FloatArray:
        return np.full(lats.shape, 500.0)


# --- settings and grid -------------------------------------------------------------------------


def test_settings_file_in_the_repository_has_the_po_thresholds() -> None:
    s = _settings()
    assert s.square_km == 1.0 and s.min_flights_shown == 3 and s.min_climb_gain_m == 200
    assert s.traffic_map_min_flights == 30 and s.thermal_map_min_flights == 5
    assert s.traffic_map_quiet_min_flights == 10
    assert s.airfield_radius_m == 2500 and s.low_save_below_m == 300
    assert s.valley_floor_radius_m == 2000 and s.engine_min_s == 60
    assert s.engine_min_gain_m == 50 and s.cluster_m == 3000 and s.fast_divisor == 3


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("square_km = 1.0", "square_km = 0.1"),
        ("fast_divisor = 3", "fast_divisor = 2.5"),
        ("cluster_km = 3.0", 'cluster_km = "x"'),
        ("[danger]", "[nodanger]"),
    ],
)
def test_impossible_settings_are_refused(tmp_path: Path, change: str, message: str) -> None:
    text = (ROOT / "routes" / "settings.toml").read_text(encoding="utf-8")
    path = tmp_path / "settings.toml"
    path.write_text(text.replace(change, message), encoding="utf-8")
    with pytest.raises(SettingsError):
        read_settings(path)


def test_missing_settings_file_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="does not exist"):
        read_settings(tmp_path / "none.toml")


def test_grid_squares_are_one_km_and_contain_their_positions() -> None:
    grid = Grid.from_settings(_settings())
    cell = grid.cell(*P)
    sw, se, ne, nw = grid.corners(cell)
    assert distance_m(*sw, *se) == pytest.approx(1000, abs=3)  # at 42.6 N, reference 42.5 N
    assert distance_m(*sw, *nw) == pytest.approx(1000, abs=1)
    assert sw[0] <= P[0] < ne[0] and sw[1] <= P[1] < ne[1]
    assert grid.cell(*grid.centre(cell)) == cell
    lats, lons = np.array([P[0], math.nan]), np.array([P[1], 13.0])
    assert grid.cells(lats, lons) == {cell}  # NaN positions are left out


# --- valley floor ------------------------------------------------------------------------------


def test_valley_floor_is_the_lowest_ground_within_the_radius() -> None:
    lats, lons = np.array([P[0]]), np.array([P[1]])
    assert valley_floor_m(Slope(1500.0), lats, lons, 2000.0)[0] == 500.0
    assert valley_floor_m(Slope(2500.0), lats, lons, 2000.0)[0] == 1500.0  # valley too far


def test_valley_floor_is_unknown_if_part_of_the_circle_is_unknown() -> None:
    lats, lons = np.array([P[0]]), np.array([P[1]])
    floor = valley_floor_m(Slope(5000.0, unknown_east_m=1000.0), lats, lons, 2000.0)
    assert math.isnan(floor[0])


# --- results: start time and fast pilots -------------------------------------------------------


def test_start_time_is_local_summer_time() -> None:
    assert local_text_to_utc_s("14:47:33") == (12 * 3600 + 47 * 60 + 33)
    assert local_text_to_utc_s("14:47") == 12 * 3600 + 47 * 60
    for bad in (None, "", "25:00:00", "aa:bb", "14"):
        assert local_text_to_utc_s(bad) is None


def test_fast_is_the_fastest_third_rounded_up_per_day_and_class() -> None:
    other = date(2026, 8, 16)
    rows = [(DAY, "corsa", f"c{i}", 100.0 + i) for i in range(7)]  # 7 finishers -> 3 fast
    rows += [(DAY, "club", "k1", 80.0), (DAY, "club", "k2", 90.0)]  # 2 finishers -> 1 fast
    rows += [(other, "corsa", "c0", 150.0)]  # slowest on DAY, but alone (fast) the next day
    assert fast_flights(rows, 3) == {"c6", "c5", "c4", "k2", "c0"}


def test_flight_scored_in_two_classes_is_fast_if_fast_in_either() -> None:
    rows = [(DAY, "unificata", "a", 100.0), (DAY, "unificata", "b", 120.0),
            (DAY, "unificata", "c", 110.0), (DAY, "corsa", "a", 100.0),
            (DAY, "corsa", "d", 90.0), (DAY, "corsa", "e", 80.0)]  # fmt: skip
    assert fast_flights(rows, 3) == {"b", "a"}


# --- AC1 traffic and AC2 thermals --------------------------------------------------------------


def test_traffic_counts_different_flights_and_fast_ones_and_hides_small_squares() -> None:
    a, b = (0, 0), (5, 5)
    per_flight = {"f1": {a, b}, "f2": {a}, "f3": {a}, "f4": {b}}
    squares = traffic_squares(per_flight, fast={"f1", "f3"}, min_flights=3)
    assert [(s.cell, s.flights, s.fast_flights) for s in squares] == [(a, 3, 2)]


def _climb(
    lat: float, lon: float, rate: float, top: float, hour: float, start: float = 0.0
) -> ClimbRow:
    return ClimbRow(start, start + 300, lat, lon, 400.0, rate, top, hour)


def test_thermal_square_has_medians_counts_and_weak_flag() -> None:
    grid = Grid.from_settings(_settings())
    climbs = [("f1", _climb(*P, 1.0, 2000.0, 13.0)), ("f1", _climb(*P, 2.0, 2200.0, 14.0)),
              ("f2", _climb(*P, 3.0, math.nan, 15.0))]  # fmt: skip
    (square,) = thermal_squares(climbs, grid, weak_below=3)
    assert square.climbs == 3 and square.flights == 2 and square.weak
    assert square.median_climb_mps == 2.0 and square.median_local_h == 14.0
    assert square.median_top_m_msl == 2100.0  # unknown top left out


def test_climbs_before_the_start_or_without_a_known_start_are_kept_apart() -> None:
    early, late = (
        _climb(*P, 1.0, 2000.0, 13.0, start=100.0),
        _climb(*P, 1.0, 2000.0, 13.0, start=500.0),
    )
    task, before = split_by_start([("a", early, 300.0), ("a", late, 300.0), ("b", late, None)])
    assert task == [("a", late)]
    assert before == [("a", early), ("b", late)]


# --- AC3 danger --------------------------------------------------------------------------------


def _low(height_m: float, where: tuple[float, float] = P) -> LowPoint:
    return LowPoint(DAY, *where, height_m, 600.0, 8.0)


def test_low_save_is_measured_above_the_valley_floor_not_the_slope_below() -> None:
    # Over the 1500 m slope, 1650 m is only 150 m above the ground below, but 1150 m above the
    # valley 1.5 km away: ridge flying, not a low save. 750 m is 250 m above the valley floor.
    result = low_saves([_low(1650.0), _low(750.0), _low(800.0)], Slope(), [AIRFIELD], _settings())
    assert [round(e.height_m or 0) for e in result.events] == [250]
    (event,) = result.events
    assert (
        event.kind == LOW_SAVE
        and "250 m above the valley floor, then +600 m in 8 min" in event.detail
    )


def test_low_point_near_an_airfield_is_not_a_low_save() -> None:
    near = destination(AIRFIELD.lat_deg, AIRFIELD.lon_deg, 0.0, 2500.0)
    terrain = Flat()
    assert low_saves([_low(600.0, near)], terrain, [AIRFIELD], _settings()).events == []
    far = destination(AIRFIELD.lat_deg, AIRFIELD.lon_deg, 0.0, 3500.0)
    assert len(low_saves([_low(600.0, far)], terrain, [AIRFIELD], _settings()).events) == 1


def test_gps_height_far_below_the_ground_is_a_faulty_log_not_a_low_save() -> None:
    terrain = Flat()
    result = low_saves([_low(400.0), _low(460.0)], terrain, [AIRFIELD], _settings())
    assert result.faulty_gps == 1  # 100 m below the 500 m ground
    assert [round(e.height_m or 0) for e in result.events] == [-40]  # within GPS/tree error


def test_low_point_with_unknown_terrain_is_counted_not_judged() -> None:
    result = low_saves([_low(600.0)], Slope(5000.0, unknown_east_m=500.0), [AIRFIELD], _settings())
    assert result.events == [] and result.terrain_unknown == 1


def _event(kind: str, metres_east: float, day: date = DAY) -> Event:
    return Event(kind, day, *destination(*P, 90.0, metres_east), "x")


def test_events_chained_within_3_km_form_a_cluster_of_one_kind() -> None:
    events = [
        _event(OUTLANDING, 0),
        _event(OUTLANDING, 2500, date(2026, 8, 16)),
        _event(OUTLANDING, 5000),
        _event(LOW_SAVE, 1000),
        _event(OUTLANDING, 20_000),
    ]
    found, single = clusters(events, 3000.0)
    (cluster,) = found
    assert cluster.kind == OUTLANDING and len(cluster.events) == 3 and cluster.days == 2
    assert distance_m(cluster.lat_deg, cluster.lon_deg, *destination(*P, 90.0, 2500)) < 50
    assert sorted(e.kind for e in single) == [LOW_SAVE, OUTLANDING]


def test_engine_save_and_field_outlanding_close_together_are_one_cluster() -> None:
    events = [_event(OUTLANDING, 0), _event(ENGINE_SAVE, 1000), _event(LOW_SAVE, 500)]
    found, single = clusters(events, 3000.0)
    (cluster,) = found
    assert cluster.kind == OUTLANDING
    assert sorted(e.kind for e in cluster.events) == [ENGINE_SAVE, OUTLANDING]
    assert [e.kind for e in single] == [LOW_SAVE]


def test_landings_at_the_home_airfield_are_not_events() -> None:
    takeoffs: list[str | None] = [*(["RIETI"] * 18), "TERNI", None]
    home = home_airfields(takeoffs, 0.10)
    assert home == {"RIETI"}
    events = [Event(AIRFIELD_LANDING, DAY, *P, "landed at RIETI", place="RIETI"),
              Event(AIRFIELD_LANDING, DAY, *P, "landed at TERNI", place="TERNI"),
              _event(OUTLANDING, 0)]  # fmt: skip
    assert [e.place for e in drop_home_landings(events, home)] == ["TERNI", None]


def test_danger_csv_keeps_each_events_own_kind_inside_a_cluster(tmp_path: Path) -> None:
    found, single = clusters([_event(OUTLANDING, 0), _event(ENGINE_SAVE, 1000)], 3000.0)
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=found,
                single_events=single)  # fmt: skip
    write_csvs(maps, Grid.from_settings(_settings()), tmp_path)
    text = (tmp_path / "danger.csv").read_text(encoding="utf-8")
    assert "\nengine save,C1,2," in text and "\noutlanding,C1,2," in text


def test_map_draws_only_busy_traffic_squares_and_thermal_dots_hidden_by_strength(
    tmp_path: Path,
) -> None:
    grid = Grid.from_settings(_settings())
    busy, quiet = TrafficSquare((1, 1), 40, 5), TrafficSquare((2, 2), 12, 1)
    strong = ThermalSquare((3, 3), 9, 6, 2.6, 2500.0, 15.0, False)
    few = ThermalSquare((4, 4), 4, 4, 0.8, 1800.0, 14.0, False)
    maps = Maps(traffic=[busy, quiet], thermals=[strong, few], thermals_before_start=[],
                clusters=[], single_events=[])  # fmt: skip

    write_kml(maps, grid, tmp_path / "m.kml", traffic_min=30, thermal_min=5, quiet_min=10)
    write_csvs(maps, grid, tmp_path)

    kml = (tmp_path / "m.kml").read_text(encoding="utf-8")
    busy_part = kml[kml.index("Traffic: squares") : kml.index("Traffic, quieter: 10-29")]
    quiet_part = kml[kml.index("Traffic, quieter: 10-29") : kml.index("Thermals: 5 or more")]
    assert "<name>40 flights</name>" in busy_part and "12 flights" not in busy_part
    assert "<name>12 flights</name>" in quiet_part and "#quiet" in quiet_part
    assert "<visibility>1</visibility>" not in quiet_part.split("</visibility>", 1)[1]
    assert ",12,1\n" in (tmp_path / "traffic.csv").read_text(encoding="utf-8")  # still listed
    strong_part = kml[kml.index("Thermals: 5 or more") : kml.index("Thermals: fewer than 5")]
    assert "2.6 m/s" in strong_part and "0.8 m/s" not in strong_part
    assert "<Point>" in strong_part and "<Polygon>" not in strong_part  # dots, not squares
    assert "<visibility>1</visibility>" not in strong_part  # off until switched on
    assert "ff800080" in kml  # strong climbs purple, never a traffic colour


def test_cluster_label_is_short_on_the_map_and_full_in_the_popup(tmp_path: Path) -> None:
    found, single = clusters([_event(OUTLANDING, 0), _event(ENGINE_SAVE, 1000)], 3000.0)
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=found,
                single_events=single)  # fmt: skip
    write_kml(maps, Grid.from_settings(_settings()), tmp_path / "m.kml", traffic_min=30,
              thermal_min=5)  # fmt: skip
    kml = (tmp_path / "m.kml").read_text(encoding="utf-8")
    assert "<name>2 outl.</name>" in kml
    assert "2 x outlanding (1 day, 1 of them engine saves): " in kml


def test_every_danger_icon_is_one_that_exists(tmp_path: Path) -> None:
    from comp_prep.routes.output import unknown_icons

    events = [_event(LOW_SAVE, 0), _event(OUTLANDING, 50_000), _event(ENGINE_SAVE, 100_000),
              Event(AIRFIELD_LANDING, DAY, *P, "x", place="X")]  # fmt: skip
    found, single = clusters(events, 3000.0)
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=found,
                single_events=single)  # fmt: skip
    write_kml(maps, Grid.from_settings(_settings()), tmp_path / "m.kml", traffic_min=30,
              thermal_min=5)  # fmt: skip
    assert unknown_icons((tmp_path / "m.kml").read_text(encoding="utf-8")) == set()
