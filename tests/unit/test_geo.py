"""Spec 003: terrain, airspace, turnpoints and landable fields."""

from __future__ import annotations

import http.client
import urllib.request
from pathlib import Path

import duckdb
import numpy as np
import pytest
from geo_fixtures import (
    FIELD,
    HOME,
    OPENAIR,
    SIZE,
    TP,
    FakeHost,
    cup,
    failing_fetch,
    ramp,
    tile_bytes,
)

from comp_prep.cli import main
from comp_prep.geo.checked_list import (
    CheckedListError,
    merge,
    parse_checked_list,
    read_checked_list,
    render,
    write_checked_list,
)
from comp_prep.geo.checks import (
    BLOCKING,
    DUPLICATE,
    DUPLICATE_RESOLVED,
    ELEVATION,
    IMPOSSIBLE,
    MISSING,
    NO_TERRAIN,
    WARNING_WORDS,
    check_points,
    warning_words,
)
from comp_prep.geo.cup import CupError, parse_coordinate, parse_cup
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.openair import OpenAirError, parse_level, parse_openair
from comp_prep.geo.run import GeoInputError, find_inputs, run_geo
from comp_prep.geo.safety import StaleDatabaseError, landables_for_safety
from comp_prep.geo.terrain import (
    TILE_HOST,
    TILE_LIST,
    Terrain,
    TerrainError,
    fetch_https,
    read_tile,
)

# --- AC1: terrain --------------------------------------------------------------------------


def _terrain(tmp_path: Path, host: FakeHost, tiles: list[tuple[int, int]]) -> Terrain:
    terrain = Terrain(tmp_path / "terrain")
    terrain.prepare(tiles, offline=False, fetch=host, pause_s=0)
    return terrain


def test_terrain_tiles_are_downloaded_once_and_reused_offline(tmp_path: Path) -> None:
    host = FakeHost({(42, 12): tile_bytes(42, 12)})
    first = Terrain(tmp_path / "t").prepare([(42, 12)], offline=False, fetch=host, pause_s=0)
    second = Terrain(tmp_path / "t").prepare([(42, 12)], offline=True, fetch=failing_fetch)

    assert first.downloaded == ["Copernicus_DSM_COG_10_N42_00_E012_00_DEM"]
    assert second.loaded == first.loaded and second.downloaded == []
    assert len(host.calls) == 2  # tile list + one tile


def test_terrain_height_is_interpolated_between_grid_points(tmp_path: Path) -> None:
    # Oracle: rows are 1/36 degree apart, height falls 10 m per row from 1000 m at 43.0 N.
    terrain = _terrain(tmp_path, FakeHost({(42, 12): tile_bytes(42, 12, ramp(42))}), [(42, 12)])

    assert terrain.height_m(43.0 - 1e-9, 12.5) == pytest.approx(1000.0)
    assert terrain.height_m(43.0 - 2 / SIZE, 12.5) == pytest.approx(980.0)
    assert terrain.height_m(43.0 - 2.5 / SIZE, 12.5) == pytest.approx(975.0)


def test_tile_not_in_the_copernicus_list_is_open_sea(tmp_path: Path) -> None:
    terrain = Terrain(tmp_path / "t")
    load = terrain.prepare([(41, 11)], offline=False, fetch=FakeHost({}), pause_s=0)

    assert load.sea == ["Copernicus_DSM_COG_10_N41_00_E011_00_DEM"]
    assert terrain.height_m(41.5, 11.5) == 0.0
    assert terrain.is_sea(41.5, 11.5) is True


def test_failed_download_gives_unknown_height_never_a_guess(tmp_path: Path) -> None:
    host = FakeHost({}, broken={"Copernicus_DSM_COG_10_N42_00_E012_00_DEM"})
    terrain = Terrain(tmp_path / "t")
    load = terrain.prepare([(42, 12)], offline=False, fetch=host, pause_s=0)

    assert "connection reset" in load.failed["Copernicus_DSM_COG_10_N42_00_E012_00_DEM"]
    assert terrain.height_m(42.5, 12.5) is None
    assert terrain.is_sea(42.5, 12.5) is None


def test_height_outside_the_loaded_area_is_unknown(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path, FakeHost({(42, 12): tile_bytes(42, 12)}), [(42, 12)])
    assert terrain.height_m(45.5, 9.5) is None


def test_tile_for_the_wrong_square_is_rejected_and_not_kept(tmp_path: Path) -> None:
    wrong = tile_bytes(42, 12, corner=(14.0, 44.0))
    terrain = Terrain(tmp_path / "t")
    load = terrain.prepare([(42, 12)], offline=False, fetch=FakeHost({(42, 12): wrong}), pause_s=0)

    assert "does not cover" in next(iter(load.failed.values()))
    assert not list((tmp_path / "t").glob("*.tif"))


def test_tile_with_impossible_heights_is_rejected(tmp_path: Path) -> None:
    heights = np.full((SIZE, SIZE), np.nan, dtype=np.float32)
    path = tmp_path / "bad.tif"
    path.write_bytes(tile_bytes(42, 12, heights))
    with pytest.raises(TerrainError, match="missing or impossible"):
        read_tile(path, 42, 12)


def test_offline_run_without_tiles_reports_them_as_missing(tmp_path: Path) -> None:
    load = Terrain(tmp_path / "t").prepare([(42, 12)], offline=True, fetch=failing_fetch)
    assert "offline" in next(iter(load.failed.values()))


def test_downloads_only_from_the_copernicus_host() -> None:
    with pytest.raises(ValueError, match="refusing"):
        fetch_https("https://example.com/tile.tif", 1000)
    with pytest.raises(ValueError, match="refusing"):
        fetch_https(f"file://{TILE_HOST}/x", 1000)


# --- AC2: airspace -------------------------------------------------------------------------


def test_airspace_zones_keep_class_name_heights_and_outline() -> None:
    result = parse_openair(OPENAIR)

    assert result.problems == []
    ctr, sector = result.zones
    assert (ctr.name, ctr.airspace_class) == ("TEST CTR", "P")
    assert ctr.floor is not None and ctr.floor.reference == "SFC"
    assert ctr.ceiling is not None
    assert (ctr.ceiling.value, ctr.ceiling.unit, ctr.ceiling.reference) == (4000, "m", "AMSL")
    # Circle of 2 NM: every outline point 3704 m from the centre.
    for lat, lon in ctr.points:
        assert distance_m(42.5, 12.5, lat, lon) == pytest.approx(3704, abs=2)
    assert sector.ceiling is not None and sector.ceiling.reference == "unstated"
    assert sector.points[-1] == pytest.approx((42.0, 12.5))
    assert len(sector.points) > 10  # the arc became points


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("SFC", (None, "", "SFC")),
        ("GND", (None, "", "SFC")),
        ("FL95", (95, "FL", "FL")),
        ("1500 ft AGL", (1500, "ft", "AGL")),
        ("2900 m AMSL", (2900, "m", "AMSL")),
        ("1220m MSL", (1220, "m", "AMSL")),
        ("4575m", (4575, "m", "unstated")),
    ],
)
def test_airspace_heights_are_parsed_as_written(
    text: str, expected: tuple[float | None, str, str]
) -> None:
    level = parse_level(text)
    assert (level.value, level.unit, level.reference) == expected
    assert level.raw == text


def test_unreadable_zone_is_listed_with_its_line_and_others_kept() -> None:
    text = OPENAIR + "\nAC R\nAN BROKEN\nAL SFC\nAH 1000m AMSL\nDP 99:99:99 N 012:00:00 E\n"
    result = parse_openair(text)

    assert [z.name for z in result.zones] == ["TEST CTR", "SECTOR B"]
    (line, reason), *_ = result.problems
    assert line == OPENAIR.count("\n") + 2 and "BROKEN" in reason


def test_airspace_zone_without_ceiling_or_centre_is_reported() -> None:
    text = (
        "AC P\nAN NO TOP\nAL SFC\nDP 42:00 N 012:00 E\nDP 42:10 N 012:00 E\nDP 42:10 N 012:10 E\n"
    )
    text += "AC P\nAN NO CENTRE\nAL SFC\nAH 1000m AMSL\nDC 1\n"
    reasons = [r for _, r in parse_openair(text).problems]
    assert any("NO TOP" in r and "ceiling" in r for r in reasons)
    assert any("NO CENTRE" in r and "centre" in r for r in reasons)


def test_file_without_any_zone_is_an_error() -> None:
    with pytest.raises(OpenAirError):
        parse_openair("* only a comment\n")


# --- AC3: turnpoints and landable fields ---------------------------------------------------


def test_waypoint_file_gives_positions_types_and_runways() -> None:
    result = parse_cup(cup(HOME, FIELD, TP))

    home, field, tp = result.waypoints
    assert result.problems == []
    assert (home.lat_deg, home.lon_deg) == pytest.approx((42.4297, 12.8489))
    assert (home.kind, home.landable, home.runway_dir_deg, home.runway_length_m) == (
        "airfield (grass)",
        True,
        15,
        800.0,
    )
    assert (field.kind, tp.kind, tp.landable) == ("outlanding field", "turnpoint", False)
    assert home.phones == ["+39 333 1234567"]
    assert field.phones == []


def test_feet_and_southern_western_coordinates() -> None:
    wp = parse_cup(cup('"X",X,,3330.000S,07030.000W,1000ft,3,,,,')).waypoints[0]
    assert (wp.lat_deg, wp.lon_deg) == pytest.approx((-33.5, -70.5))
    assert wp.elevation_m == pytest.approx(304.8)


def test_unreadable_waypoint_line_is_reported_with_line_number() -> None:
    result = parse_cup(cup(HOME, '"BAD",BAD,,4299.000N,01250.000E,300m,3,,,,', TP))
    assert [w.name for w in result.waypoints] == ["HOME", "001TP"]
    assert result.problems[0][0] == 3 and "out of range" in result.problems[0][1]


def test_waypoint_file_without_required_columns_is_an_error() -> None:
    with pytest.raises(CupError, match="lat"):
        parse_cup("name,code\nA,B\n")


def test_coordinate_with_wrong_degree_digits_is_refused() -> None:
    with pytest.raises(ValueError, match="degree digits"):
        parse_coordinate("01250.934N", "lat")


def test_related_tasks_section_is_not_read_as_waypoints() -> None:
    result = parse_cup(cup(HOME, "-----Related Tasks-----", '"Task",,"HOME"'))
    assert [w.name for w in result.waypoints] == ["HOME"]


# --- AC4: plausibility checks --------------------------------------------------------------


def _checked(tmp_path: Path, *lines: str) -> dict[str, list[str]]:
    terrain = _terrain(tmp_path, FakeHost({(42, 12): tile_bytes(42, 12)}), [(42, 12)])
    points = check_points(parse_cup(cup(*lines)).waypoints, terrain)
    return {p.waypoint.name: p.kinds for p in points}


def test_position_far_from_rieti_is_impossible(tmp_path: Path) -> None:
    kinds = _checked(tmp_path, '"P Far",FAR,,4213.750N,00121.183E,378.0m,1,,,,')
    assert kinds["P Far"] == [IMPOSSIBLE]


def test_landable_field_at_sea_is_impossible(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path, FakeHost({}), [(42, 11)])
    wp = parse_cup(cup('"WET",WET,,4230.000N,01130.000E,0m,3,90,300m,,')).waypoints
    assert IMPOSSIBLE in check_points(wp, terrain)[0].kinds


def test_points_close_together_or_with_the_same_name_are_duplicates(tmp_path: Path) -> None:
    twin = '"FIELD2",F2,,4230.050N,01230.000E,700.0m,3,90,300.0m,,'  # 93 m north of FIELD
    same_name = '"field",F3,,4235.000N,01235.000E,400.0m,3,90,300.0m,,'
    kinds = _checked(tmp_path, FIELD, twin, same_name, TP)
    assert DUPLICATE in kinds["FIELD2"] and DUPLICATE in kinds["field"]
    assert DUPLICATE in kinds["FIELD"]


def test_turnpoint_on_top_of_an_airfield_is_not_a_duplicate(tmp_path: Path) -> None:
    tp_on_home = '"001HOME",001H,,4225.782N,01250.934E,391.0m,1,,,,'
    kinds = _checked(tmp_path, HOME, tp_on_home)
    assert DUPLICATE not in kinds["HOME"] and DUPLICATE not in kinds["001HOME"]


def test_stated_elevation_far_from_terrain_is_flagged(tmp_path: Path) -> None:
    # Synthetic terrain is 400 m everywhere: 451 m is flagged, 449 m is not.
    high = '"HIGH",HIGH,,4230.000N,01230.000E,451.0m,3,90,300.0m,,'
    ok = '"OK",OK,,4235.000N,01235.000E,449.0m,3,90,300.0m,,'
    kinds = _checked(tmp_path, high, ok)
    assert ELEVATION in kinds["HIGH"] and ELEVATION not in kinds["OK"]


def test_landable_field_without_terrain_height_is_flagged(tmp_path: Path) -> None:
    kinds = _checked(tmp_path, '"NORTH",N,,4330.000N,01230.000E,400m,3,90,300m,,')
    assert NO_TERRAIN in kinds["NORTH"]


def test_warning_words_are_found_once_each() -> None:
    text = "X-ARQATA - generic - VERY SHORT - OBSTACLES !!! last resort, narrow"
    assert warning_words(text) == ["VERY SHORT", "LAST RESORT", "GENERIC", "OBSTACLES", "NARROW"]
    assert warning_words("SHORT field") == ["SHORT"]
    assert warning_words("Shortcut road") == []


def test_warning_words_and_missing_runway_data_are_findings(tmp_path: Path) -> None:
    line = '"GEN",GEN,,4230.000N,01230.000E,400m,3,0,0.0m,,"generic area - VERY SHORT"'
    kinds = _checked(tmp_path, line)
    assert WARNING_WORDS in kinds["GEN"] and MISSING in kinds["GEN"]


# --- AC5: checked list ---------------------------------------------------------------------


def _landables(*lines: str) -> list:  # type: ignore[type-arg]
    return [w for w in parse_cup(cup(*lines)).waypoints if w.landable]


def test_new_fields_start_not_checked_and_turnpoints_are_left_out() -> None:
    result = merge([], _landables(HOME, FIELD, TP))
    assert [(e.name, e.checked) for e in result.entries] == [("HOME", "no"), ("FIELD", "no")]
    assert result.entries[0].phone == "+39 333 1234567"
    assert result.added == ["HOME", "FIELD"]


def test_po_entries_are_never_overwritten() -> None:
    first = merge([], _landables(HOME, FIELD)).entries
    text = render(first).replace(
        "HOME,HOME,airfield (grass),42.429700,12.848900,391,15,800,+39 333 1234567,no,,,",
        "HOME,HOME,airfield (grass),42.429700,12.848900,391,15,800,+39 333 1234567,yes,"
        "2027-03-01,walked it; wires at east end,",
    )
    again = merge(parse_checked_list(text), _landables(HOME, FIELD)).entries

    home = again[0]
    assert (home.checked, home.checked_on, home.notes) == (
        "yes",
        "2027-03-01",
        "walked it; wires at east end",
    )


def _checked_home(moved_line: str) -> tuple[str, str]:
    entries = merge([], _landables(HOME)).entries
    text = render(entries).replace(",no,,,", ",yes,2027-03-01,ok,")
    result = merge(parse_checked_list(text), _landables(moved_line))
    entry = result.entries[0]
    return entry.checked, entry.status


def test_checked_field_moved_by_the_organisers_must_be_checked_again() -> None:
    moved = HOME.replace("4225.782N", "4225.900N")  # ~220 m north
    checked, status = _checked_home(moved)
    assert checked == "re-check" and "moved it by 2" in status


def test_checked_field_with_changed_elevation_must_be_checked_again() -> None:
    checked, status = _checked_home(HOME.replace("391.0m", "420.0m"))
    assert checked == "re-check" and "391 m to 420 m" in status


def test_small_organiser_changes_keep_the_checked_position() -> None:
    entries = merge([], _landables(HOME)).entries
    text = render(entries).replace(",no,,,", ",yes,2027-03-01,ok,")
    nudged = HOME.replace("4225.782N", "4225.800N").replace("391.0m", "395.0m")  # 33 m, +4 m
    entry = merge(parse_checked_list(text), _landables(nudged)).entries[0]
    assert entry.checked == "yes"
    assert (entry.lat_deg, entry.elevation_m) == (42.4297, 391)


def test_field_removed_by_the_organisers_is_kept_and_marked() -> None:
    entries = merge([], _landables(HOME, FIELD)).entries
    result = merge(entries, _landables(HOME))
    assert result.gone == ["FIELD"]
    assert result.entries[-1].status == "not in organisers' file"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (",no,,,", ",maybe,,,"),
        ("42.429700", "north"),
    ],
)
def test_malformed_checked_list_stops_with_the_line_number(change: str, message: str) -> None:
    text = render(merge([], _landables(HOME)).entries).replace(change, message)
    with pytest.raises(CheckedListError, match="line 2"):
        parse_checked_list(text)


def test_same_field_twice_in_the_checked_list_is_an_error() -> None:
    text = render(merge([], _landables(HOME)).entries)
    with pytest.raises(CheckedListError, match="already on line 2"):
        parse_checked_list(text + text.split("\n", 1)[1])


def test_checked_list_without_required_columns_is_an_error() -> None:
    with pytest.raises(CheckedListError, match="line 1"):
        parse_checked_list("name,code\nHOME,HOME\n")


def test_checked_list_saved_by_excel_with_semicolons_is_read() -> None:
    text = (
        "name;code;latitude;longitude;elevation_m;checked;notes\n"
        "HOME;HOME;42,4297;12,8489;391;Yes;ok\n"
    )
    (entry,) = parse_checked_list(text)
    assert (entry.lat_deg, entry.checked, entry.notes) == (42.4297, "yes", "ok")


def test_checked_list_is_written_only_when_it_changes(tmp_path: Path) -> None:
    path = tmp_path / "landables" / "checked.csv"
    entries = merge([], _landables(HOME)).entries
    assert write_checked_list(path, entries) is True
    assert write_checked_list(path, entries) is False
    assert read_checked_list(path) == entries
    assert read_checked_list(tmp_path / "missing.csv") == []


# --- AC6-AC8: the command, safety function, re-runs ----------------------------------------


@pytest.fixture
def inbox(tmp_path: Path) -> Path:
    downloads = tmp_path / "data" / "inbox" / "cim-2026" / "downloads"
    downloads.mkdir(parents=True)
    far_dup = '"FIELD TWIN",FT,,4230.000N,01230.000E,700.0m,3,90,300.0m,,'
    (downloads / "TP.cup").write_text(cup(HOME, FIELD, far_dup, TP), encoding="utf-8")
    (downloads / "AS.txt").write_text(OPENAIR, encoding="utf-8")
    (downloads / "notes.txt").write_text("not airspace", encoding="utf-8")
    return tmp_path / "data" / "inbox"


def _run(tmp_path: Path, inbox: Path, fetch: FakeHost | object, **kw: object) -> int:
    return run_geo(
        inbox=inbox,
        out=tmp_path / "data" / "geo",
        checked_path=tmp_path / "landables" / "checked.csv",
        cup=None,
        airspace=None,
        offline=bool(kw.get("offline", False)),
        terrain_dir=tmp_path / "data" / "terrain",
        fetch=fetch,  # type: ignore[arg-type]
    )


def _host() -> FakeHost:
    return FakeHost({(42, 12): tile_bytes(42, 12)})


def _set_checked(path: Path, name: str) -> None:
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    lines = [ln.replace(",no,,,", ",yes,2027-03-01,ok,") if ln.startswith(name + ",") else ln
             for ln in lines]  # fmt: skip
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_command_loads_everything_and_prints_a_summary(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, inbox, _host()) == 0

    out = capsys.readouterr().out
    # The 20 km margin reaches into the (unlisted, so open-sea) tile east of N42 E012.
    assert "Terrain tiles: 1 loaded (1 downloaded now), 1 open sea, 0 FAILED" in out
    assert "Airspace (AS.txt): 2 zones loaded, 0 could not be read" in out
    assert "Landable fields: 3" in out and "not checked 3" in out
    assert "Findings on landable fields: duplicate 2" in out
    with duckdb.connect(str(tmp_path / "data" / "geo" / "geo.duckdb"), read_only=True) as con:
        assert con.execute("SELECT count(*) FROM airspace_zones").fetchone() == (2,)
        kinds = {r[0] for r in con.execute("SELECT kind FROM sources").fetchall()}
    assert kinds == {"waypoints", "airspace", "checked list"}


def test_suspicious_field_list_puts_landable_fields_and_worst_findings_first(
    tmp_path: Path, inbox: Path
) -> None:
    _run(tmp_path, inbox, _host())

    rows = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig").splitlines()
    assert rows[1].startswith("duplicate,FIELD") and rows[2].startswith("duplicate,FIELD")
    assert rows[-1].split(",")[3] == "turnpoint"
    page = (tmp_path / "data/geo/suspicious-fields.html").read_text("utf-8")
    assert "<caption>" in page and "Copernicus" in page


def test_only_checked_fields_without_blocking_findings_are_used_for_safety(
    tmp_path: Path, inbox: Path
) -> None:
    checked = tmp_path / "landables" / "checked.csv"
    _run(tmp_path, inbox, _host())
    assert landables_for_safety(tmp_path / "data/geo/geo.duckdb", checked) == []
    _set_checked(checked, "HOME")
    _run(tmp_path, inbox, _host())

    safe = landables_for_safety(tmp_path / "data/geo/geo.duckdb", checked)

    assert [s.name for s in safe] == ["HOME"]  # FIELD and FIELD TWIN are not checked
    assert safe[0].terrain_m == pytest.approx(400.0)


def test_safety_function_refuses_an_outdated_database(tmp_path: Path, inbox: Path) -> None:
    checked = tmp_path / "landables" / "checked.csv"
    _run(tmp_path, inbox, _host())
    _set_checked(checked, "HOME")  # edited after the run
    with pytest.raises(StaleDatabaseError, match="run `comp-prep geo` again"):
        landables_for_safety(tmp_path / "data/geo/geo.duckdb", checked)
    with pytest.raises(StaleDatabaseError, match="first"):
        landables_for_safety(tmp_path / "nothing.duckdb", checked)


def test_rerun_gives_the_same_result_and_works_offline(tmp_path: Path, inbox: Path) -> None:
    _run(tmp_path, inbox, _host())
    db = tmp_path / "data/geo/geo.duckdb"
    with duckdb.connect(str(db), read_only=True) as con:
        before = con.execute("SELECT * FROM waypoints ORDER BY line").fetchall()

    assert _run(tmp_path, inbox, failing_fetch, offline=True) == 0

    with duckdb.connect(str(db), read_only=True) as con:
        assert con.execute("SELECT * FROM waypoints ORDER BY line").fetchall() == before


def test_failed_terrain_tile_makes_the_run_report_a_problem(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    host = FakeHost({}, broken={"Copernicus_DSM_COG_10_N42_00_E012_00_DEM"})
    assert _run(tmp_path, inbox, host) == 1
    out = capsys.readouterr().out
    assert "1 FAILED" in out and "no terrain height" in out


def test_malformed_checked_list_stops_before_anything_is_written(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checked = tmp_path / "landables" / "checked.csv"
    checked.parent.mkdir()
    checked.write_text("name,code,latitude,longitude,elevation_m,checked\nA,A,42,12,1,ja\n")

    assert _run(tmp_path, inbox, failing_fetch) == 2
    assert "line 2" in capsys.readouterr().out
    assert not (tmp_path / "data" / "geo").exists()


def test_newest_competition_files_are_chosen_and_ambiguity_is_refused(
    tmp_path: Path, inbox: Path
) -> None:
    older = inbox / "cim-2025" / "downloads"
    older.mkdir(parents=True)
    (older / "Old.cup").write_text(cup(TP), encoding="utf-8")
    assert find_inputs(inbox).cup.name == "TP.cup"
    (inbox / "cim-2026" / "downloads" / "Other.cup").write_text(cup(FIELD), encoding="utf-8")
    with pytest.raises(GeoInputError, match="--cup"):
        find_inputs(inbox)


def test_geo_command_refuses_to_write_outside_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["geo", "--out", str(tmp_path / "elsewhere")]) == 2
    assert "Refusing" in capsys.readouterr().out


def test_arc_by_angles_runs_the_chosen_way_round() -> None:
    text = (
        "AC R\nAN QUARTER\nAL SFC\nAH 1000m AMSL\nV X=42:30:00 N 012:30:00 E\n"
        "DP 42:30:00 N 012:30:00 E\nV D=-\nDA 1,90,0\n"
    )
    zone = parse_openair(text).zones[0]
    arc = zone.points[1:]
    # Anticlockwise from east (90) to north (0): every point 1 NM out, ending due north.
    assert all(distance_m(42.5, 12.5, lat, lon) == pytest.approx(1852, abs=2) for lat, lon in arc)
    assert arc[0][1] > 12.5 and arc[-1][0] > 42.5
    assert len(arc) == 46


# --- Review round 1: every blocking rule proven end to end; failure handling --------------

SEA_FIELD = '"SEAFIELD",SEA,,4230.000N,01130.000E,0m,3,90,300m,,'  # tile N42 E011: not listed
EAST_FIELD = '"EASTFIELD",EAST,,4230.000N,01330.000E,400m,3,90,300m,,'  # tile N42 E013: broken
FAR_FIELD = '"FARFIELD",FAR,,4030.000N,00630.000E,400m,3,90,300m,,'  # ~560 km from Rieti
NEAR_SOUTH = '"SOUTHFIELD",SOUTH,,4030.000N,01530.000E,400m,3,90,300m,,'  # ~300 km: plausible


def _write_cup(inbox: Path, *lines: str) -> None:
    (inbox / "cim-2026" / "downloads" / "TP.cup").write_text(cup(*lines), encoding="utf-8")


def _safe_names(tmp_path: Path) -> list[str]:
    db, checked = tmp_path / "data/geo/geo.duckdb", tmp_path / "landables" / "checked.csv"
    return [s.name for s in landables_for_safety(db, checked)]


def test_blocking_findings_are_exactly_the_agreed_three() -> None:
    assert frozenset({IMPOSSIBLE, DUPLICATE, NO_TERRAIN}) == BLOCKING


def test_checked_fields_at_sea_far_away_or_without_terrain_are_never_used(
    tmp_path: Path, inbox: Path
) -> None:
    _write_cup(inbox, HOME, SEA_FIELD, EAST_FIELD, FAR_FIELD)
    host = FakeHost(
        {(42, 12): tile_bytes(42, 12)}, broken={"Copernicus_DSM_COG_10_N42_00_E013_00_DEM"}
    )
    _run(tmp_path, inbox, host)
    for name in ("HOME", "SEAFIELD", "EASTFIELD", "FARFIELD"):
        _set_checked(tmp_path / "landables" / "checked.csv", name)
    _run(tmp_path, inbox, host)

    assert _safe_names(tmp_path) == ["HOME"]


def test_field_to_be_checked_again_is_never_used(tmp_path: Path, inbox: Path) -> None:
    _write_cup(inbox, HOME)
    _run(tmp_path, inbox, _host())
    _set_checked(tmp_path / "landables" / "checked.csv", "HOME")
    _run(tmp_path, inbox, _host())
    assert _safe_names(tmp_path) == ["HOME"]

    _write_cup(inbox, HOME.replace("4225.782N", "4226.000N"))  # organisers move it ~400 m
    _run(tmp_path, inbox, _host())

    assert _safe_names(tmp_path) == []
    assert ",re-check," in (tmp_path / "landables" / "checked.csv").read_text("utf-8-sig")


def test_position_beyond_500_km_is_impossible_but_300_km_is_not(tmp_path: Path) -> None:
    terrain = _terrain(tmp_path, FakeHost({}), [])
    far, south = check_points(parse_cup(cup(FAR_FIELD, NEAR_SOUTH)).waypoints, terrain)
    assert far.findings[0].kind == IMPOSSIBLE
    assert "limit 500 km" in far.findings[0].reason
    assert IMPOSSIBLE not in south.kinds


def test_unclosed_quote_is_reported_instead_of_swallowing_the_next_line() -> None:
    broken = '"A",A,,4230.000N,01230.000E,400m,3,90,300m,,"short'
    result = parse_cup(cup(broken, FIELD, TP, '"BAD",BAD,,9999.000N,01230.000E,1m,3,,,,'))

    # The quote opened on line 2 closes at the start of line 3: FIELD is lost, and reported.
    assert [w.name for w in result.waypoints] == ["001TP"]
    assert result.problems[0] == (2, "unclosed quote joins lines 2-3; none of them was read")
    assert result.problems[1][0] == 5


def test_reported_line_numbers_are_file_lines() -> None:
    multi = '"M",M,,4230.000N,01230.000E,400m,3,90,300m,,"two\nlines"'
    result = parse_cup(cup(multi, '"BAD",BAD,,9999.000N,01230.000E,1m,3,,,,', FIELD))
    assert result.problems[0][0] == 2
    assert result.problems[1][0] == 4 and "lat" in result.problems[1][1]
    assert [w.name for w in result.waypoints] == ["FIELD"]


def test_line_with_more_columns_than_the_header_is_refused() -> None:
    result = parse_cup(cup(FIELD + ",extra,columns"))
    assert result.waypoints == [] and "columns" in result.problems[0][1]


def test_checked_list_errors_name_the_file_line_after_a_multiline_note() -> None:
    text = render(merge([], _landables(HOME, FIELD)).entries)
    text = text.replace(",no,,,\nFIELD", ',no,,"line one\nline two",\nFIELD', 1)
    text = text.replace("FIELD,FIELD,outlanding field,42.500000", "FIELD,FIELD,x,north")
    with pytest.raises(CheckedListError, match="line 4"):
        parse_checked_list(text)


def test_empty_checked_list_file_stops_the_run(tmp_path: Path) -> None:
    path = tmp_path / "checked.csv"
    path.write_text("")
    with pytest.raises(CheckedListError, match="empty"):
        read_checked_list(path)


def test_damaged_tile_is_reported_as_failed_and_not_kept(tmp_path: Path) -> None:
    data = bytearray(tile_bytes(42, 12, ramp(42), compression="zlib"))
    data[-400:-200] = b"\x00" * 200  # damage the image data, keep the header
    host = FakeHost({(42, 12): bytes(data)})
    terrain = Terrain(tmp_path / "t")
    load = terrain.prepare([(42, 12)], offline=False, fetch=host, pause_s=0)

    assert "Copernicus_DSM_COG_10_N42_00_E012_00_DEM" in load.failed
    assert terrain.height_m(42.5, 12.5) is None
    assert sorted(p.name for p in (tmp_path / "t").iterdir()) == ["tileList.txt"]


def test_damaged_tile_list_makes_tiles_failed_never_sea(tmp_path: Path) -> None:
    folder = tmp_path / "t"
    Terrain(folder).prepare([(42, 12)], offline=False, fetch=_host(), pause_s=0)
    listing = folder / "tileList.txt"
    listing.write_text(listing.read_text().splitlines()[0] + "\n")  # truncated

    terrain = Terrain(folder)
    load = terrain.prepare([(42, 13)], offline=True, fetch=failing_fetch)

    assert load.sea == [] and "damaged" in load.list_problem
    assert terrain.height_m(42.5, 13.5) is None


def test_tile_list_that_cannot_be_downloaded_says_why(tmp_path: Path) -> None:
    def offline_host(url: str, max_bytes: int) -> bytes:
        raise OSError("proxy refused")

    load = Terrain(tmp_path / "t").prepare([(42, 12)], offline=False, fetch=offline_host)
    assert "proxy refused" in load.list_problem
    assert load.failed and not load.sea


class _Response:
    def __init__(self, url: str, body: bytes = b"data") -> None:
        self.url, self.body = url, body

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def geturl(self) -> str:
        return self.url

    def read(self, n: int) -> bytes:
        return self.body[:n]


def test_redirect_away_from_the_copernicus_host_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        urllib.request, "urlopen", lambda *a, **k: _Response("https://evil.example/x.tif")
    )
    with pytest.raises(ValueError, match="redirected"):
        fetch_https(f"{TILE_HOST}/{TILE_LIST}", 1000)


def test_broken_off_download_is_a_failed_download_not_a_crash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(*args: object, **kwargs: object) -> _Response:
        raise http.client.IncompleteRead(b"partial")

    monkeypatch.setattr(urllib.request, "urlopen", broken)
    with pytest.raises(OSError, match="IncompleteRead"):
        fetch_https(f"{TILE_HOST}/{TILE_LIST}", 1000)


# --- PO decision 2026-11-30: a duplicate pair may be used through the one checked entry -------

TWIN = '"FIELD TWIN",FT,,4230.050N,01230.000E,710.0m,3,90,300.0m,,'  # 93 m away, +10 m


def _check_and_run(tmp_path: Path, inbox: Path, *names: str) -> list[str]:
    _run(tmp_path, inbox, _host())
    for name in names:
        _set_checked(tmp_path / "landables" / "checked.csv", name)
    _run(tmp_path, inbox, _host())
    return _safe_names(tmp_path)


def test_the_one_checked_entry_of_a_duplicate_pair_is_used_and_its_twin_is_not(
    tmp_path: Path, inbox: Path
) -> None:
    _write_cup(inbox, FIELD, TWIN)
    assert _check_and_run(tmp_path, inbox, "FIELD") == ["FIELD"]
    with duckdb.connect(str(tmp_path / "data/geo/geo.duckdb"), read_only=True) as con:
        kinds = dict(con.execute("SELECT name, finding_kinds FROM waypoints").fetchall())
    assert DUPLICATE_RESOLVED in kinds["FIELD"] and DUPLICATE in kinds["FIELD TWIN"]


def test_duplicate_pair_with_both_entries_checked_is_not_used(tmp_path: Path, inbox: Path) -> None:
    _write_cup(inbox, FIELD, TWIN)
    assert _check_and_run(tmp_path, inbox, "FIELD", "FIELD TWIN") == []
    page = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig")
    assert "set one back to no" in page


def test_duplicate_pair_that_disagrees_on_elevation_is_not_used(
    tmp_path: Path, inbox: Path
) -> None:
    _write_cup(inbox, FIELD, TWIN.replace("710.0m", "730.0m"))  # 30 m apart in elevation
    assert _check_and_run(tmp_path, inbox, "FIELD") == []


def test_same_name_far_apart_is_not_the_same_place(tmp_path: Path, inbox: Path) -> None:
    namesake = '"field",F3,,4235.000N,01235.000E,700.0m,3,90,300.0m,,'  # ~11 km away
    _write_cup(inbox, FIELD, namesake)
    assert _check_and_run(tmp_path, inbox, "FIELD") == []


def test_same_name_and_code_twice_is_never_used(tmp_path: Path, inbox: Path) -> None:
    _write_cup(inbox, FIELD, FIELD.replace("700.0m", "705.0m"))
    assert _check_and_run(tmp_path, inbox, "FIELD") == []
    page = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig")
    assert "cannot tell the entries apart" in page


# --- PO report 2026-11-30: "set to yes in Numbers, ran again, back to no" ------------------


def test_checked_list_with_old_mac_line_endings_is_read() -> None:
    text = render(merge([], _landables(HOME, FIELD)).entries).replace(",no,,,", ",yes,,,", 1)
    (home, field) = parse_checked_list(text.replace("\n", "\r"))
    assert (home.checked, field.checked) == ("yes", "no")


def test_run_says_which_checked_list_it_read_and_warns_about_lost_checks(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checked = tmp_path / "landables" / "checked.csv"
    _run(tmp_path, inbox, _host())
    assert f"{checked.resolve()} (created new)" in capsys.readouterr().out
    text = checked.read_text("utf-8-sig").replace("HOME,HOME,", "HOME,H0ME,")  # code changed
    checked.write_text(text.replace(",no,,,", ",yes,2026-11-30,ok,", 1), encoding="utf-8")

    _run(tmp_path, inbox, _host())

    out = capsys.readouterr().out
    assert "WARNING: 1 field(s) you marked yes" in out and "HOME" in out


def test_checked_entry_with_one_agreeing_and_one_disagreeing_twin_is_not_used(
    tmp_path: Path, inbox: Path
) -> None:
    third = '"FIELD 3",F3,,4229.950N,01230.000E,740.0m,3,90,300.0m,,'  # 93 m south, +40 m
    _write_cup(inbox, FIELD, TWIN, third)
    assert _check_and_run(tmp_path, inbox, "FIELD") == []


def test_twin_without_elevation_is_never_the_same_place(tmp_path: Path, inbox: Path) -> None:
    _write_cup(inbox, FIELD, TWIN.replace("710.0m", ""))
    assert _check_and_run(tmp_path, inbox, "FIELD") == []


def test_checked_entry_without_elevation_is_never_the_same_place(
    tmp_path: Path, inbox: Path
) -> None:
    _write_cup(inbox, FIELD.replace("700.0m", ""), TWIN)
    assert _check_and_run(tmp_path, inbox, "FIELD") == []


@pytest.mark.parametrize(("twin_elevation", "used"), [("720.0m", ["FIELD"]), ("721.0m", [])])
def test_twins_agree_up_to_20_m_of_elevation(
    tmp_path: Path, inbox: Path, twin_elevation: str, used: list[str]
) -> None:
    _write_cup(inbox, FIELD, TWIN.replace("710.0m", twin_elevation))
    assert _check_and_run(tmp_path, inbox, "FIELD") == used


def test_names_differing_only_in_case_cannot_be_told_apart(tmp_path: Path, inbox: Path) -> None:
    _write_cup(inbox, FIELD, FIELD.replace('"FIELD",FIELD', '"Field",field'))
    assert _check_and_run(tmp_path, inbox, "FIELD") == []
    page = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig")
    assert "cannot tell the entries apart" in page


_HUGE = "x" * 200_000  # larger than the csv module's field limit: a csv.Error


def test_broken_csv_in_the_checked_list_names_the_line() -> None:
    with pytest.raises(CheckedListError, match="line 2"):
        parse_checked_list(
            f'name,code,latitude,longitude,elevation_m,checked\n"{_HUGE}",A,1,1,1,no\n'
        )


def test_broken_csv_in_the_waypoint_file_names_the_line() -> None:
    with pytest.raises(CupError, match="line 2"):
        parse_cup(cup(f'"{_HUGE}",A,,4230.000N,01230.000E,1m,3,,,,'))
