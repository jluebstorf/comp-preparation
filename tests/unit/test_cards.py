"""Spec 004: safety-height cards — polar, minimum safe height (oracle tests), inputs. Synthetic."""

from __future__ import annotations

import math
from pathlib import Path

import duckdb
import numpy as np
import pytest
from geo_fixtures import SIZE, FakeHost, tile_bytes

from comp_prep.cards.airspace import Limit, Zone, inside, limits_near_band
from comp_prep.cards.polar import Polar, PolarError
from comp_prep.cards.safe_height import (
    best_reach,
    required_height,
    round_up_10,
    section_result,
)
from comp_prep.cards.sections import Section, SectionsError, parse_sections, read_sections
from comp_prep.cards.settings import Settings, SettingsError, read_settings
from comp_prep.cards.wind import headwind
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable
from comp_prep.geo.terrain import Terrain

ROOT = Path(__file__).resolve().parents[2]

# A polar that is a clean parabola: sink = 0.001 v² + 0.4 (v in m/s). Best glide without wind at
# v = sqrt(0.4 / 0.001) = 20 m/s (72 km/h): sink 0.8 m/s, ratio 25; with sink 25 % worse: 20.
CLEAN = ((72.0, 0.8), (108.0, 1.3), (144.0, 2.0))


def _settings(**changes: object) -> Settings:
    values: dict[str, object] = {
        "polar_source": "test parabola",
        "polar_points": CLEAN,
        "sink_factor": 1.25,
        "wind_percentile": 75.0,
        "wind_minimum_kmh": 15.0,
        "arrival_above_field_m": 300.0,
        "gps_margin_m": 30.0,
        "terrain_clearance_m": 150.0,
        "airspace_warning_m": 300.0,
        "point_spacing_m": 500.0,
        "path_sample_m": 25.0,
        "highest_start_m": 4000.0,
    }
    values.update(changes)
    return Settings(**values)  # type: ignore[arg-type]


def _field(name: str, lat: float, lon: float, height: float = 400.0, **kw: object) -> SafeLandable:
    values: dict[str, object] = {
        "name": name, "code": name, "kind": "outlanding field", "lat_deg": lat, "lon_deg": lon,
        "elevation_m": height, "terrain_m": height, "runway_dir_deg": None,
        "runway_length_m": None, "warnings": [], "source": "organisers", "basis": CHECKED_BY_PO,
        "colour": None, "emergency_only": False, "rating_note": "",
    }  # fmt: skip
    values.update(kw)
    return SafeLandable(**values)  # type: ignore[arg-type]


def _terrain(tmp_path: Path, heights: np.ndarray | None = None) -> Terrain:
    terrain = Terrain(tmp_path / "terrain")
    terrain.prepare(
        [(42, 12)], offline=False, fetch=FakeHost({(42, 12): tile_bytes(42, 12, heights)}),
        pause_s=0,
    )  # fmt: skip
    return terrain


# --- Polar --------------------------------------------------------------------------------


def test_polar_best_glide_without_wind_matches_the_hand_calculation() -> None:
    glide = Polar.from_points(CLEAN, 1.0).best_glide(0)
    assert glide.ratio == pytest.approx(25.0)
    assert glide.speed_kmh == pytest.approx(72.0)


def test_worse_sink_lowers_the_glide_ratio_by_the_same_factor() -> None:
    assert Polar.from_points(CLEAN, 1.25).best_glide(0).ratio == pytest.approx(20.0)


def test_headwind_glide_matches_the_hand_calculation() -> None:
    # w = 5 m/s (18 km/h): v = 5 + sqrt(25 + 400) = 25.6155 m/s; sink = 0.001 v² + 0.4 = 1.05617;
    # ratio over ground = (v - w) / sink = 19.519; with sink 25 % worse: 15.615.
    glide = Polar.from_points(CLEAN, 1.25).best_glide(18.0)
    assert glide.ratio == pytest.approx(15.6155, abs=1e-3)
    assert glide.speed_kmh == pytest.approx(25.6155 * 3.6, abs=1e-2)


def test_xcsoar_ls3_polar_gives_about_41_and_34_5_when_degraded() -> None:
    settings = read_settings(ROOT / "sections" / "assumptions.toml")
    polar = Polar.from_points(settings.polar_points, 1.0)
    assert polar.best_glide(0).ratio == pytest.approx(41.4, abs=0.2)
    degraded = Polar.from_points(settings.polar_points, settings.sink_factor)
    assert degraded.best_glide(0).ratio == pytest.approx(34.5, abs=0.2)


def test_polar_that_does_not_curve_upwards_is_refused() -> None:
    with pytest.raises(PolarError, match="curve upwards"):
        Polar.from_points(((80.0, 1.0), (120.0, 1.5), (160.0, 1.8)), 1.0)


# --- AC2: minimum safe height (oracle tests) ------------------------------------------------


def test_flat_terrain_needs_field_height_arrival_glide_and_gps_margin(tmp_path: Path) -> None:
    # Field 10 km away on flat 400 m terrain, ratio 20: 400 + 300 + 10000/20 + 30 = 1230 m.
    terrain = _terrain(tmp_path)
    lat, lon = 42.4, 12.5
    field_lat = lat + 10_000 / distance_m(0, 0, 1, 0)
    field = _field("F", field_lat, lon)
    d = distance_m(lat, lon, field_lat, lon)
    assert d == pytest.approx(10_000, abs=1)

    found = required_height(lat, lon, field, ratio=20.0, terrain=terrain, settings=_settings())

    assert found is not None
    height, limited_by = found
    assert height == pytest.approx(400 + 300 + d / 20 + 30)
    assert limited_by == "arrival"


def test_ridge_in_the_glide_path_raises_the_height_by_terrain_clearance(tmp_path: Path) -> None:
    # A 2000 m ridge along latitude 42.5 (one grid row; synthetic grid step 1/36 degree). The
    # highest grid point around a sample counts, so the ridge counts for every sample up to
    # 42.5 + 1/36. Needed: 2000 + 150 + x/20 + 30 with x = distance to latitude 42.5 + 1/36.
    heights = np.full((SIZE, SIZE), 400.0, dtype=np.float32)
    heights[18, :] = 2000.0  # row 18 = latitude 43 - 18/36 = 42.5
    terrain = _terrain(tmp_path, heights)
    lat, lon, field_lat = 42.40, 12.5, 42.60
    field = _field("F", field_lat, lon)
    x_ridge_far = distance_m(lat, lon, 42.5 + 1 / SIZE, lon)

    found = required_height(lat, lon, field, ratio=20.0, terrain=terrain, settings=_settings())

    assert found is not None
    height, limited_by = found
    assert limited_by == "terrain"
    expected = 2000 + 150 + x_ridge_far / 20 + 30
    assert expected - 25 / 20 - 0.01 <= height <= expected + 0.01  # within one 25 m sample


def test_no_peak_is_missed_between_two_samples(tmp_path: Path) -> None:
    # A single 3000 m grid point; a glide path passing between grid points still meets it.
    heights = np.full((SIZE, SIZE), 400.0, dtype=np.float32)
    heights[18, 18] = 3000.0  # 42.5 N, 12.5 E
    terrain = _terrain(tmp_path, heights)
    field = _field("F", 42.6, 12.5 + 0.3 / SIZE)

    found = required_height(42.4, 12.5 + 0.3 / SIZE, field, ratio=20.0, terrain=terrain,
                            settings=_settings())  # fmt: skip

    assert found is not None and found[0] > 3000 + 150


def test_headwind_ratio_is_used_for_the_glide(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)
    ratio = Polar.from_points(CLEAN, 1.25).best_glide(18.0).ratio  # 15.6155 (oracle above)
    field_lat = 42.4 + 10_000 / distance_m(0, 0, 1, 0)

    found = required_height(42.4, 12.5, _field("F", field_lat, 12.5), ratio=ratio,
                            terrain=terrain, settings=_settings())  # fmt: skip

    assert found is not None
    assert found[0] == pytest.approx(400 + 300 + 10_000 / 15.6155 + 30, abs=0.1)


def test_path_with_unknown_terrain_is_never_used(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)  # only tile N42 E012 is known
    field = _field("F", 42.5, 13.2)  # in tile N42 E013, not loaded
    assert required_height(42.5, 12.9, field, ratio=20.0, terrain=terrain,
                           settings=_settings()) is None  # fmt: skip


def test_the_field_needing_the_least_height_is_chosen(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)
    near, far = _field("NEAR", 42.45, 12.5), _field("FAR", 42.70, 12.5)
    reach = best_reach(42.4, 12.5, [far, near], ratio=20.0, terrain=terrain, settings=_settings())
    assert reach is not None and reach.field.name == "NEAR"


def test_out_of_reach_from_the_highest_start_is_no_safe_glide(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)
    far = _field("FAR", 42.95, 12.5)  # ~61 km: 400 + 300 + 3050 + 30 > 2000
    settings = _settings(highest_start_m=2000.0)
    assert best_reach(42.4, 12.5, [far], ratio=20.0, terrain=terrain, settings=settings) is None


def _section(**kw: object) -> Section:
    values: dict[str, object] = {"line": 2, "name": "Test", "start_lat": 42.40, "start_lon": 12.5,
              "end_lat": 42.45, "end_lon": 12.5, "corridor_km": 3.0, "notes": ""}  # fmt: skip
    values.update(kw)
    return Section(**values)  # type: ignore[arg-type]


def test_card_minimum_is_the_highest_point_rounded_up_to_10_m(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)
    field = _field("F", 42.40, 12.5)  # at the start: the far end needs the most height
    result = section_result(_section(), [field], ratio=20.0, headwind_kmh=15.0, terrain=terrain,
                            settings=_settings())  # fmt: skip
    d_end = distance_m(42.45, 12.5, 42.40, 12.5)
    raw = 400 + 300 + d_end / 20 + 30
    assert result.min_safe_m_msl == math.ceil(raw / 10) * 10
    assert result.min_safe_m_msl >= raw  # never rounded down
    assert result.critical is not None and result.critical.along_m == pytest.approx(d_end)
    assert [f.name for f in result.fields_relied_on] == ["F"]


def test_rounding_never_goes_down() -> None:
    assert round_up_10(1231.0) == 1240.0
    assert round_up_10(1230.0) == 1230.0
    assert round_up_10(1230.0000001) == 1240.0


def test_point_without_any_reachable_field_makes_the_card_say_no_safe_glide(
    tmp_path: Path,
) -> None:
    terrain = _terrain(tmp_path)
    result = section_result(_section(), [], ratio=20.0, headwind_kmh=15.0, terrain=terrain,
                            settings=_settings())  # fmt: skip
    assert result.min_safe_m_msl is None and len(result.no_safe_glide) == len(result.points)


def test_emergency_only_field_is_not_planned_but_shown_separately(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)
    red = _field("RED", 42.43, 12.5, emergency_only=True, colour="red")
    far = _field("GREEN", 42.70, 12.5, colour="green")
    result = section_result(_section(), [red, far], ratio=20.0, headwind_kmh=15.0,
                            terrain=terrain, settings=_settings())  # fmt: skip
    assert [f.name for f in result.fields_relied_on] == ["GREEN"]
    assert result.min_safe_with_emergency_m_msl is not None
    assert result.min_safe_m_msl is not None
    assert result.min_safe_with_emergency_m_msl < result.min_safe_m_msl


# --- AC1 and AC6: crossings and assumptions files -------------------------------------------


def test_the_six_crossings_file_in_the_repository_is_valid() -> None:
    names = [s.name for s in read_sections(ROOT / "sections" / "sections.csv")]
    assert len(names) == 6 and "Terminillo" in names


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("X,42.4,12.5,abc,12.6,3,", "end_lat 'abc' is not a number"),
        ("X,42.4,12.5,52.4,12.6,3,", "km from Rieti"),
        ("X,42.4,12.5,42.401,12.5,3,", "shorter than 1 km"),
        ("X,42.4,12.5,42.5,12.6,0,", "corridor_km"),
        (",42.4,12.5,42.5,12.6,3,", "name is empty"),
    ],
)
def test_bad_crossing_line_stops_with_its_line_number(row: str, message: str) -> None:
    text = "name,start_lat,start_lon,end_lat,end_lon,corridor_km,notes\n" + row + "\n"
    with pytest.raises(SectionsError, match=f"line 2: .*{message}|{message}"):
        parse_sections(text)


def test_same_crossing_name_twice_is_refused() -> None:
    row = "A,42.4,12.5,42.5,12.6,3,"
    text = "name,start_lat,start_lon,end_lat,end_lon,corridor_km,notes\n" + row + "\n" + row
    with pytest.raises(SectionsError, match="used twice"):
        parse_sections(text)


def test_crossings_saved_by_excel_with_semicolons_are_read() -> None:
    text = "name;start_lat;start_lon;end_lat;end_lon;corridor_km;notes\nA;42,4;12,5;42,5;12,6;3;x\n"
    (section,) = parse_sections(text)
    assert section.start_lat == pytest.approx(42.4)


def test_assumptions_file_in_the_repository_holds_the_agreed_values() -> None:
    s = read_settings(ROOT / "sections" / "assumptions.toml")
    assert (s.arrival_above_field_m, s.gps_margin_m, s.terrain_clearance_m) == (300, 30, 150)
    assert (s.sink_factor, s.wind_percentile, s.wind_minimum_kmh) == (1.2, 75, 15)
    assert s.path_sample_m < 30  # finer than the terrain grid
    assert any("150 m above the terrain" in line for line in s.lines())


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("sink_factor = 1.20", "sink_factor = 0.9"),
        ("path_sample_m = 25", "path_sample_m = 100"),
        ("terrain_clearance_m = 150", "terrain_clearance_m = 20"),
    ],
)
def test_assumption_that_would_be_optimistic_is_refused(
    tmp_path: Path, change: str, message: str
) -> None:
    text = (ROOT / "sections" / "assumptions.toml").read_text(encoding="utf-8")
    assert change in text
    path = tmp_path / "a.toml"
    path.write_text(text.replace(change, message), encoding="utf-8")
    with pytest.raises(SettingsError, match="outside"):
        read_settings(path)


def test_missing_assumptions_file_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(SettingsError, match="does not exist"):
        read_settings(tmp_path / "none.toml")


# --- Headwind -------------------------------------------------------------------------------


def _wind_db(path: Path, winds: list[tuple[float, bool]]) -> Path:
    """One row per day (each wind on its own day)."""
    with duckdb.connect(str(path)) as con:
        con.execute("CREATE TABLE day_wind (day DATE, wind_kmh DOUBLE, weak BOOLEAN)")
        con.executemany(
            "INSERT INTO day_wind VALUES (DATE '2026-08-01' + ?::INTEGER, ?, ?)",
            [(i, w, weak) for i, (w, weak) in enumerate(winds)],
        )
    return path


def test_headwind_is_the_75th_percentile_of_reliable_day_winds(tmp_path: Path) -> None:
    db = _wind_db(tmp_path / "f.duckdb", [(10, False), (20, False), (30, False), (40, False),
                                          (90, True)])  # fmt: skip
    wind = headwind(db, _settings())
    assert wind.kmh == pytest.approx(32.5)  # numpy percentile of 10, 20, 30, 40 at 75 %
    assert "4 days' strongest wind" in wind.note


def test_headwind_is_never_below_the_minimum(tmp_path: Path) -> None:
    db = _wind_db(tmp_path / "f.duckdb", [(5, False), (8, False)])
    assert headwind(db, _settings()).kmh == 15.0


def test_without_flight_data_the_minimum_headwind_is_used_and_said(tmp_path: Path) -> None:
    wind = headwind(tmp_path / "missing.duckdb", _settings())
    assert wind.kmh == 15.0 and "no wind data" in wind.note


# --- AC4: airspace near the band -------------------------------------------------------------


SQUARE = [(42.0, 12.0), (42.0, 13.0), (43.0, 13.0), (43.0, 12.0)]


def test_point_in_zone_outline() -> None:
    assert inside(42.5, 12.5, SQUARE) and not inside(41.5, 12.5, SQUARE)


def test_airspace_limit_within_300_m_of_the_band_is_a_warning() -> None:
    zone = Zone("SECTOR B", SQUARE, [Limit("SECTOR B", "floor", "2900m AMSL", 2900.0)])
    assert limits_near_band([(42.5, 12.5)], [zone], 1800, 2650, 300) == zone.limits
    assert limits_near_band([(42.5, 12.5)], [zone], 1800, 2500, 300) == []
    assert limits_near_band([(41.5, 12.5)], [zone], 1800, 2650, 300) == []  # not over the line


# --- Review round 1 -------------------------------------------------------------------------


def _band_wind_db(path: Path, rows: list[tuple[str, int, float, bool]]) -> Path:
    with duckdb.connect(str(path)) as con:
        con.execute("CREATE TABLE day_wind (day DATE, band_low_m INTEGER, wind_kmh DOUBLE, "
                    "weak BOOLEAN)")  # fmt: skip
        con.executemany("INSERT INTO day_wind VALUES (?, ?, ?, ?)", rows)
    return path


def test_weak_low_band_winds_do_not_lower_the_headwind(tmp_path: Path) -> None:
    # Four days; the strong wind is in the 2000 m band, the 500 m band is calm. Each day counts
    # once with its strongest wind: 20, 30, 40, 50 -> 75th percentile 42.5 km/h. Pooling all
    # rows (with the calm 5 km/h rows) would give 33.75 km/h.
    rows = []
    for i, strong in enumerate((20.0, 30.0, 40.0, 50.0)):
        day = f"2026-08-0{i + 1}"
        rows += [(day, 500, 5.0, False), (day, 2000, strong, False)]
    wind = headwind(_band_wind_db(tmp_path / "f.duckdb", rows), _settings())
    assert wind.kmh == pytest.approx(42.5)
    assert wind.from_data and "4 days' strongest wind" in wind.note


def test_minimum_headwind_without_data_is_flagged(tmp_path: Path) -> None:
    assert headwind(tmp_path / "none.duckdb", _settings()).from_data is False
    db = _band_wind_db(tmp_path / "f.duckdb", [("2026-08-01", 500, 30.0, True)])
    assert headwind(db, _settings()).from_data is False  # only weak values


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ("gps_margin_m = 30", "gps_margin_m = 20"),
        ("airspace_warning_m = 300", "airspace_warning_m = 200"),
    ],
)
def test_adr_0011_margins_cannot_be_lowered(tmp_path: Path, change: str, message: str) -> None:
    text = (ROOT / "sections" / "assumptions.toml").read_text(encoding="utf-8")
    assert change in text
    path = tmp_path / "a.toml"
    path.write_text(text.replace(change, message), encoding="utf-8")
    with pytest.raises(SettingsError, match="outside"):
        read_settings(path)


def test_crossings_file_not_in_utf8_is_a_clear_error(tmp_path: Path) -> None:
    path = tmp_path / "s.csv"
    path.write_bytes("name,start_lat,start_lon,end_lat,end_lon,corridor_km,notes\n"
                     "Citt\xe0,42.4,12.5,42.5,12.6,3,\n".encode("cp1252"))  # fmt: skip
    with pytest.raises(SectionsError, match="CSV UTF-8"):
        read_sections(path)


def test_ridge_pushing_the_need_above_the_highest_start_is_no_safe_glide(tmp_path: Path) -> None:
    # Arrival alone needs 400 + 300 + ~22 km / 20 + 30 = ~1842 m (< 3000 m), but a 3000 m ridge
    # halfway needs more than 3000 + 150: above the highest start of 3000 m -> no safe glide.
    heights = np.full((SIZE, SIZE), 400.0, dtype=np.float32)
    heights[18, :] = 3000.0
    terrain = _terrain(tmp_path, heights)
    field = _field("F", 42.60, 12.5)
    settings = _settings(highest_start_m=3000.0)
    assert best_reach(42.40, 12.5, [field], ratio=20.0, terrain=terrain, settings=settings) is None


def test_unknown_terrain_on_a_path_is_marked_on_the_result(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path)
    near_unknown = _field("EAST", 42.42, 13.05)  # tile N42 E013 is not loaded
    result = section_result(_section(), [near_unknown], ratio=20.0, headwind_kmh=15.0,
                            terrain=terrain, settings=_settings())  # fmt: skip
    assert result.terrain_unknown and result.min_safe_m_msl is None


def test_flight_level_and_feet_limits_are_converted_to_metres(tmp_path: Path) -> None:
    from comp_prep.cards.airspace import read_zones

    db = tmp_path / "geo.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute(
            "CREATE TABLE airspace_zones (line INTEGER, name VARCHAR, floor_raw VARCHAR, "
            "floor_value DOUBLE, floor_unit VARCHAR, floor_reference VARCHAR, ceiling_raw VARCHAR,"
            " ceiling_value DOUBLE, ceiling_unit VARCHAR, ceiling_reference VARCHAR, "
            "outline_lat_deg DOUBLE[], outline_lon_deg DOUBLE[])"
        )
        con.execute(
            "INSERT INTO airspace_zones VALUES (1, 'TMA', '6000ft AMSL', 6000, 'ft', 'AMSL', "
            "'FL95', 95, 'FL', 'FL', [42.0, 42.0, 43.0, 43.0], [12.0, 13.0, 13.0, 12.0])"
        )
        con.execute(
            "INSERT INTO airspace_zones VALUES (2, 'LOW', 'SFC', NULL, '', 'SFC', '1000ft AGL', "
            "1000, 'ft', 'AGL', [42.0, 42.0, 43.0], [12.0, 13.0, 13.0])"
        )
    tma, low = read_zones(db)
    converted = [(lim.which, round(lim.approx_m)) for lim in tma.limits]
    assert converted == [("floor", 1829), ("ceiling", 2896)]
    assert low.limits == []  # ground-relative limits are not compared with sea-level heights
