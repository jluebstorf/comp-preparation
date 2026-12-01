"""Spec 006 AC7-AC8: ``comp-prep task`` end to end on synthetic data (flat 400 m terrain)."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import duckdb
import pytest
from geo_fixtures import FakeHost, tile_bytes

from comp_prep.cli import main
from comp_prep.flights.store import _SCHEMA as FLIGHTS_SCHEMA
from comp_prep.geo.geometry import destination
from comp_prep.geo.safety import file_sha256
from comp_prep.geo.store import _SCHEMA as GEO_SCHEMA
from comp_prep.geo.terrain import Terrain
from comp_prep.routes.network_file import FORMAT
from comp_prep.task.run import organisers_cup, run_task, safe_name

ROOT = Path(__file__).resolve().parents[2]
ORIGIN = (42.45, 12.60)
HEADER = "name,code,country,lat,lon,elev,style,rwdir,rwlen,freq,desc"


def _east(km: float) -> tuple[float, float]:
    return destination(*ORIGIN, 90.0, km * 1000) if km else ORIGIN


def _dm(value: float, axis: str) -> str:
    d = int(value)
    m = (value - d) * 60
    return f"{d:02d}{m:06.3f}N" if axis == "lat" else f"{d:03d}{m:06.3f}E"


def _task_file(path: Path, *, aat: bool = False, tp_km: float = 40.0,
               aat_time: str = "03:00:00", tp_zone: str = "R1=3000m,A1=180") -> Path:  # fmt: skip
    points = {"S": _east(-3), "TP": _east(tp_km), "F": _east(-3)}
    rows = [HEADER] + [
        f'"{n}","{n}",IT,{_dm(p[0], "lat")},{_dm(p[1], "lon")},400m,1,,,,'
        for n, p in points.items()
    ]
    rows += ["-----Related Tasks-----", '"Synthetic day","","S","TP","F",""']
    if aat and aat_time:
        rows.append(f"Options,TaskTime={aat_time}")
    rows += ["ObsZone=0,Style=2,R1=5000m,A1=180,Line=1", f"ObsZone=1,Style=1,{tp_zone}",
             "ObsZone=2,Style=3,R1=3000m,A1=180"]  # fmt: skip
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def _network(path: Path) -> None:
    areas = [("T1", _east(0)), ("T2", _east(20)), ("T3", _east(40))]
    data = {
        "format": FORMAT,
        "areas": [{"name": n, "lat": p[0], "lon": p[1], "flights": 20, "median_top_m_msl": 3000.0,
                   "p90_top_m_msl": 3500.0, "tops_known": 40} for n, p in areas],
        "routes": [
            {"name": f"R{i}", "start": a[0], "end": b[0], "path": [list(a[1]), list(b[1])],
             "flights": 12, "days": 5, "fast_flights": 6, "reached_share": 1.0,
             "landed_out_reasons": [], "fast_start_m_msl": 1600.0, "fast_start_flights": 6}
            for i, (a, b) in enumerate([(areas[0], areas[1]), (areas[1], areas[2]),
                                        (areas[2], areas[1]), (areas[1], areas[0])], 1)
        ],
        "danger": [{"kind": "outlanding", "lat": _east(30)[0], "lon": _east(30)[1], "events": 3}],
        "aat_speed_kmh": 120.0, "aat_speed_days": 10,
        "turn_spots": [],
    }  # fmt: skip
    path.write_text(json.dumps(data), encoding="utf-8")


def _setup(tmp_path: Path) -> dict[str, Path]:
    checked = tmp_path / "checked.csv"
    checked.write_text("name,checked\nFA,yes\nFB,yes\nFC,yes\n", encoding="utf-8")
    geo_db = tmp_path / "geo.duckdb"
    with duckdb.connect(str(geo_db)) as con:
        con.execute(GEO_SCHEMA)
        con.execute("INSERT INTO sources VALUES ('checked list', ?, ?)",
                    [str(checked), file_sha256(checked)])  # fmt: skip
        for name, km in (("FA", 0), ("FB", 20), ("FC", 40)):
            lat, lon = _east(km)
            con.execute(
                "INSERT INTO waypoints (name, code, kind, landable, lat_deg, lon_deg, "
                "elevation_m, terrain_m, finding_kinds, findings, source, checked) VALUES "
                "(?, ?, 'outlanding field', true, ?, ?, 400, 400, [], [], 'organisers', 'yes')",
                [name, name, lat, lon],
            )
    flights_db = tmp_path / "flights.duckdb"
    with duckdb.connect(str(flights_db)) as con:
        con.execute(FLIGHTS_SCHEMA)
        for day in range(1, 11):
            con.execute("INSERT INTO day_wind VALUES (?, 1000, 12, 270, 20, 0.9, 10, 5, false, "
                        "false)", [f"2026-08-{day:02d}"])  # fmt: skip
    network = tmp_path / "network.json"
    _network(network)
    terrain_dir = tmp_path / "terrain"
    tiles = {(42, 12): tile_bytes(42, 12), (42, 13): tile_bytes(42, 13)}
    Terrain(terrain_dir).prepare(list(tiles), offline=False, fetch=FakeHost(tiles), pause_s=0)
    return {"checked": checked, "geo": geo_db, "flights": flights_db, "network": network,
            "terrain": terrain_dir, "out": tmp_path / "out"}  # fmt: skip


def _run(paths: dict[str, Path], task: Path, cup: Path | None = None,
         finish_min: float | None = None, speed: float | None = None) -> int:  # fmt: skip
    return run_task(
        task_file=task, network_path=paths["network"], flights_db=paths["flights"],
        geo_db=paths["geo"], checked_path=paths["checked"],
        safety_settings_path=ROOT / "sections" / "assumptions.toml",
        terrain_dir=paths["terrain"], organisers_cup=cup, out=paths["out"],
        finish_min_m_msl=finish_min, speed_kmh=speed, today=date(2027, 8, 3),
    )  # fmt: skip


def test_command_prints_the_task_and_options_and_writes_one_pdf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    task = _task_file(tmp_path / "day.cup")

    code = _run(paths, task, cup=task)

    printed = capsys.readouterr().out
    assert code == 0, printed
    assert "Task 'Synthetic day': racing task, 1 turnpoint(s)" in printed
    assert "start  S: line 10 km" in printed and "turn   TP: cylinder 3 km" in printed
    assert "Option 1 (most flown by fast pilots" in printed
    assert "T1: leave for T2: at least" in printed
    pdf = paths["out"] / "2027-08-03-Synthetic_day.pdf"  # dated: a new day never overwrites
    data = pdf.read_bytes()
    assert (
        data.startswith(b"%PDF") and data.count(b"/Type /Page\n") + data.count(b"/Type /Page ") >= 2
    )
    assert not list(paths["out"].glob("*.tmp"))
    assert "WARNING" not in printed


def test_turnpoint_missing_from_the_organisers_file_is_warned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    organisers = tmp_path / "org.cup"
    organisers.write_text(HEADER + '\n"S","S",IT,4227.000N,01236.000E,400m,1,,,,\n',
                          encoding="utf-8")  # fmt: skip
    _run(paths, _task_file(tmp_path / "day.cup"), cup=organisers)
    assert "WARNING: TP is not in the organisers' turnpoint file" in capsys.readouterr().out


def test_unreadable_organisers_file_is_a_warning_only(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    broken = tmp_path / "org.cup"
    broken.write_text("nothing,here\n", encoding="utf-8")
    code = _run(paths, _task_file(tmp_path / "day.cup"), cup=broken)
    assert code == 0
    assert "organisers' turnpoint file could not be read" in capsys.readouterr().out


AAT_ZONE = "R1=15000m,A1=180,AAT=1"  # the area: 15 km around TP (40 km east): T3 inside


def _aat(tmp_path: Path, **kw: str) -> Path:
    return _task_file(tmp_path / "day.cup", aat=True, aat_time=kw.get("time", "00:30:00"),
                      tp_zone=kw.get("zone", AAT_ZONE))  # fmt: skip


def test_aat_prints_areas_speed_turns_and_writes_a_pdf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)

    code = _run(paths, _aat(tmp_path), speed=120.0)

    printed = capsys.readouterr().out
    assert code == 0, printed
    assert "assigned area task" in printed and "turn   TP: cylinder 15 km" in printed
    assert "minimum time 0:30; speed 120 km/h (your speed (--speed))" in printed
    # target 35 min at 120 km/h = 70 km (window to 100 km): turning at T3 is 86 km
    assert "planned 86 km = 0:43 at 120 km/h (minimum time 0:30)" in printed
    assert "planned  climb area T3" in printed and "be here by 0:22 after start" in printed
    assert "nearer   TP 1/4 deep (computed) -15 km -0:08: 1450 m OK" in printed
    assert "farther  TP 3/4 deep (computed) +15 km +0:07: 1450 m CAUTION" in printed
    assert (paths["out"] / "2027-08-03-Synthetic_day.pdf").read_bytes().startswith(b"%PDF")


def test_aat_without_a_speed_uses_the_typical_past_speed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    assert _run(paths, _aat(tmp_path)) == 0
    assert "speed 120 km/h (typical AAT speed of the fast 15 m pilots (10 past AAT days)" in (
        capsys.readouterr().out
    )


def test_aat_too_short_for_the_speed_says_so(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    assert _run(paths, _aat(tmp_path, time="03:00:00"), speed=120.0) == 0
    assert "task ends early at this speed" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("kw", "speed", "message"),
    [
        ({"time": ""}, 120.0, "this AAT has no minimum time"),
        ({}, 30.0, "a speed of 30 km/h is outside 50-200 km/h"),
        ({}, 250.0, "outside 50-200 km/h"),
        ({"zone": "Style=2,R1=15000m,A1=45,AAT=1"}, 120.0,
         "only cylinders and sectors with known sides"),
    ],
)  # fmt: skip
def test_aat_refusals_write_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], kw: dict[str, str], speed: float,
    message: str,
) -> None:  # fmt: skip
    paths = _setup(tmp_path)
    assert _run(paths, _aat(tmp_path, **kw), speed=speed) == 2
    assert message in capsys.readouterr().out
    assert not paths["out"].exists()


def test_aat_without_any_speed_asks_for_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    data = json.loads(paths["network"].read_text(encoding="utf-8"))
    data["aat_speed_kmh"] = None
    paths["network"].write_text(json.dumps(data), encoding="utf-8")
    assert _run(paths, _aat(tmp_path)) == 2
    assert "give your expected speed with --speed" in capsys.readouterr().out


def test_bad_task_file_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    paths = _setup(tmp_path)
    bad = tmp_path / "day.cup"
    bad.write_text(HEADER + "\n", encoding="utf-8")
    assert _run(paths, bad) == 2
    assert "Cannot read the task: the file has no task section" in capsys.readouterr().out


def test_missing_network_says_run_routes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    paths["network"].unlink()
    assert _run(paths, _task_file(tmp_path / "day.cup")) == 2
    assert "run comp-prep routes first" in capsys.readouterr().out


def test_network_older_than_the_flights_says_run_routes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    old = paths["network"].stat().st_mtime - 100
    os.utime(paths["network"], (old, old))
    assert _run(paths, _task_file(tmp_path / "day.cup")) == 2
    assert "older than the flight database; run comp-prep routes" in capsys.readouterr().out


def test_changed_checked_list_stops_the_plan(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    paths["checked"].write_text("name,checked\nFA,yes\n", encoding="utf-8")
    assert _run(paths, _task_file(tmp_path / "day.cup")) == 2
    assert "changed since the last run" in capsys.readouterr().out


def test_locked_geo_database_is_a_plain_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    paths["geo"].write_bytes(b"not a database")
    assert _run(paths, _task_file(tmp_path / "day.cup")) == 2
    assert "a database cannot be read" in capsys.readouterr().out


def test_turnpoint_too_far_from_every_area_gives_no_sheet(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    assert _run(paths, _task_file(tmp_path / "day.cup", tp_km=-300)) == 1
    assert "No way around the task was found" in capsys.readouterr().out


def test_missing_terrain_and_wind_are_warned_with_exit_1(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    for tif in paths["terrain"].glob("*E013*"):
        tif.unlink()
    assert _run(paths, _task_file(tmp_path / "day.cup")) == 1
    assert "terrain tile(s) missing" in capsys.readouterr().out
    (tmp_path / "again").mkdir()
    paths = _setup(tmp_path / "again")
    paths["flights"].unlink()
    assert _run(paths, _task_file(tmp_path / "day2.cup")) == 1
    assert "headwind is only the minimum" in capsys.readouterr().out


def test_cli_refuses_to_write_outside_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    task = _task_file(tmp_path / "day.cup")
    assert main(["task", str(task), "--out", str(tmp_path / "elsewhere")]) == 2
    assert "Refusing to write outside data/" in capsys.readouterr().out


def test_organisers_cup_not_found_is_a_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert organisers_cup(tmp_path) is None
    assert "turnpoints not checked against the organisers' file" in capsys.readouterr().out


def test_sheet_file_name_is_safe() -> None:
    assert safe_name("2026-08-19 corsa/T2") == "2026-08-19_corsa_T2"
    assert safe_name("///") == "task"


def test_minimum_finish_height_from_the_briefing_is_used(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    assert _run(paths, _task_file(tmp_path / "day.cup"), finish_min=1500.0) == 0
    printed = capsys.readouterr().out
    assert "minimum finish height: 1500 m MSL" in printed
    assert "set by the minimum finish height" in printed


def test_impossible_finish_height_from_the_briefing_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    assert _run(paths, _task_file(tmp_path / "day.cup"), finish_min=-5.0) == 2
    assert "minimum finish height -5 m is impossible" in capsys.readouterr().out


def test_every_warning_is_printed_before_the_exit_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _setup(tmp_path)
    for tif in paths["terrain"].glob("*E013*"):
        tif.unlink()
    paths["flights"].unlink()
    assert _run(paths, _task_file(tmp_path / "day.cup")) == 1
    printed = capsys.readouterr().out
    assert "terrain tile(s) missing" in printed and "headwind is only the minimum" in printed
