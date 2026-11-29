"""Spec 002 - flight processing: one test (or more) per AC, on synthetic flights."""

from __future__ import annotations

import math
import socket
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pytest
from igc_fixtures import Sim, standard_flight
from soaringspot_fixtures import Row, daily_html, overview_html, task_html

from comp_prep.cli import main
from comp_prep.flights.altitude import altitude_msl, pressure_to_qnh_altitude
from comp_prep.flights.daystats import DatedClimb, day_climb_tops, day_winds
from comp_prep.flights.igc import IgcError, read_track
from comp_prep.flights.phases import split_flight

DAY = date(2026, 8, 15)


def _write(tmp_path: Path, sim: Sim) -> Path:
    path = tmp_path / "68F_AA.igc"
    path.write_text(sim.igc(), encoding="utf-8")
    return path


def _phases(tmp_path: Path, sim: Sim, qnh: float | None = 1014.0):  # type: ignore[no-untyped-def]
    track = read_track(_write(tmp_path, sim))
    altitude = altitude_msl(track, qnh)
    phases = split_flight(track, altitude.alt_m_msl, altitude.alt_gps_m_msl)
    assert phases is not None
    return track, altitude, phases


@pytest.fixture
def inbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A competition folder with one day (overview, daily, task page with QNH) and two flights."""
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "data" / "inbox" / "test-2026"
    (root / "pages").mkdir(parents=True)
    (root / "igc").mkdir()
    pages = {
        "overview.html": overview_html({"corsa": [("15/08/2026", "task:10")]}),
        "daily.html": daily_html(
            "corsa",
            10,
            "2026-08-15",
            [Row("1.", "AA", "Pilot Alpha", "JS3 15m"), Row("2.", "BB", "Pilot Bravo", "LS 8 15m")],
        ),
        "task.html": task_html("corsa", 10, "2026-08-15"),
    }
    for name, content in pages.items():
        (root / "pages" / name).write_text(content, encoding="utf-8")
    (root / "igc" / "68F_AA.igc").write_text(
        standard_flight(wind_kmh=18.0, wind_from_deg=270.0).igc(cid="AA"), encoding="utf-8"
    )
    (root / "igc" / "68F_BB.igc").write_text(
        standard_flight(wind_kmh=18.0, wind_from_deg=270.0).igc(cid="BB"), encoding="utf-8"
    )
    return tmp_path / "data" / "inbox"


# AC1 - read flight logs ------------------------------------------------------------------------


def test_fixes_are_read_with_altitudes_and_engine_sensors(tmp_path: Path) -> None:
    track = read_track(_write(tmp_path, standard_flight()))
    assert len(track.t_s) == len(standard_flight().rows)
    assert track.enl is not None and track.mop is not None
    assert track.gps_altitude_is_ellipsoid
    assert track.lat_deg[0] == pytest.approx(42.4297, abs=1e-4)


@pytest.mark.parametrize(
    ("content", "reason"),
    [
        ("garbage", "not an IGC file"),
        ("AXXX\nHFDTE150826\nB1200004225781N01250934EA0039000438\n", "too few"),
    ],
)
def test_unreadable_logs_raise_a_plain_reason(tmp_path: Path, content: str, reason: str) -> None:
    path = tmp_path / "x.igc"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(IgcError, match=reason):
        read_track(path)


def test_log_with_many_broken_fixes_is_rejected(tmp_path: Path) -> None:
    text = standard_flight().igc()
    lines = text.splitlines()
    broken = [
        line[:20] if line.startswith("B") and i % 5 == 0 else line for i, line in enumerate(lines)
    ]
    path = tmp_path / "y.igc"
    path.write_text("\n".join(broken), encoding="utf-8")
    with pytest.raises(IgcError, match="unreadable"):
        read_track(path)


def test_unreadable_log_is_reported_and_others_processed(
    inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (inbox / "test-2026" / "igc" / "68F_BB.igc").write_text(
        "AXXX\nHFDTE150826\nHFCIDCOMPETITIONID:BB\n", encoding="utf-8"
    )
    assert main(["flights"]) == 1
    out = capsys.readouterr().out
    assert "Flights processed: 1" in out
    assert "68F_BB.igc: only 0 usable position fixes" in out


# AC2 - altitude --------------------------------------------------------------------------------


def test_qnh_correction_matches_the_standard_atmosphere() -> None:
    # Oracle: 10 hPa above standard is about 83 m near sea level (ISA, ~8.3 m/hPa).
    assert pressure_to_qnh_altitude(np.array([0.0]), 1013.25)[0] == pytest.approx(0.0, abs=0.01)
    assert pressure_to_qnh_altitude(np.array([0.0]), 1023.25)[0] == pytest.approx(82.9, abs=0.5)
    assert pressure_to_qnh_altitude(np.array([3000.0]), 1013.25)[0] == pytest.approx(3000.0)


def test_altitude_uses_pressure_and_qnh(tmp_path: Path) -> None:
    _, altitude, _ = _phases(tmp_path, standard_flight())
    assert altitude.source == "pressure+QNH" and not altitude.uncertain
    assert altitude.alt_m_msl[0] == pytest.approx(390.0, abs=1.5)
    assert np.nanmax(altitude.alt_m_msl) == pytest.approx(
        np.max([r[3] for r in standard_flight().rows]), abs=2
    )


def test_warm_air_difference_in_flight_is_not_a_problem(tmp_path: Path) -> None:
    _, altitude, phases = _phases(tmp_path, standard_flight(warm_air_m_per_km=70.0))
    assert not altitude.uncertain
    top = max(phases.climbs, key=lambda c: c.top_m)
    assert top.top_gps_m - top.top_m == pytest.approx(70.0 * (top.top_m - 390) / 1000, abs=5)


def test_wrong_qnh_is_caught_on_the_ground(tmp_path: Path) -> None:
    _, altitude, _ = _phases(tmp_path, standard_flight(), qnh=1004.0)
    assert altitude.uncertain
    assert "on the ground pressure and GPS altitude differ" in altitude.reasons[0]


def test_missing_qnh_is_flagged(tmp_path: Path) -> None:
    _, altitude, _ = _phases(tmp_path, standard_flight(), qnh=None)
    assert altitude.uncertain and altitude.source == "pressure (no QNH)"


# AC3 - engine runs -----------------------------------------------------------------------------


def test_engine_run_in_flight_is_excluded_and_reported(tmp_path: Path) -> None:
    sim = Sim().ground(60).tow(300).glide(120).engine(120).glide(200).circle(240, 2.0)
    sim.glide(300).land()
    _, _, phases = _phases(tmp_path, sim)
    assert len(phases.engine_runs) == 1
    run = phases.engine_runs[0]
    assert run.end_s - run.start_s == pytest.approx(120, abs=12)
    for climb in phases.climbs:
        assert climb.end_s < run.start_s or climb.start_s > run.end_s


def test_tow_and_landing_noise_are_not_engine_runs(tmp_path: Path) -> None:
    _, _, phases = _phases(tmp_path, standard_flight())
    assert phases.engine_runs == ()


# AC4 - climbs and glides -----------------------------------------------------------------------


def test_thermals_are_found_with_their_climb_rate(tmp_path: Path) -> None:
    _, altitude, phases = _phases(tmp_path, standard_flight())
    assert len(phases.climbs) == 2
    first, second = phases.climbs
    assert first.climb_mps == pytest.approx(2.0, abs=0.15)
    assert second.climb_mps == pytest.approx(1.5, abs=0.15)
    assert first.gain_m == pytest.approx(600, abs=50)
    release_alt = float(
        np.interp(phases.release_s, read_track(tmp_path / "68F_AA.igc").t_s, altitude.alt_m_msl)
    )
    assert 1100 < release_alt < 1350  # tow: 280 s at 3 m/s from 390 m


def test_glides_give_distance_and_glide_ratio(tmp_path: Path) -> None:
    _, _, phases = _phases(tmp_path, standard_flight())
    first, second = phases.climbs
    between = next(g for g in phases.glides if g.start_s == first.end_s)
    assert between.end_s == second.start_s
    # 300 s at 40 m/s and 1 m/s sink: 12 km, 300 m lost -> 40:1, 144 km/h
    assert between.distance_km == pytest.approx(12.0, abs=0.5)
    assert between.glide_ratio == pytest.approx(40.0, abs=2)
    assert between.speed_kmh == pytest.approx(144.0, abs=5)


def test_straight_flight_has_no_climbs(tmp_path: Path) -> None:
    _, _, phases = _phases(tmp_path, Sim().ground(60).tow(300).glide(600).land())
    assert phases.climbs == ()


# AC5 / AC6 / AC7 / AC9 via the command ---------------------------------------------------------


def test_command_writes_flights_climbs_glides_and_day_values(
    inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["flights"]) == 0
    out = capsys.readouterr().out
    assert "Flights processed: 2" in out and "Pilot" not in out
    with duckdb.connect("data/flights/flights.duckdb", read_only=True) as con:
        flights = con.execute(
            "SELECT cn, n_climbs, round(avg_climb_mps, 1), scored, wingspan_m FROM flights "
            "ORDER BY cn"
        ).fetchall()
        climbs = con.execute("SELECT count(*) FROM climbs").fetchone()
        labels = con.execute("SELECT DISTINCT label FROM day_climb_tops").fetchall()
    assert flights == [("AA", 2, 1.8, True, 15.0), ("BB", 2, 1.8, True, 15.0)]
    assert climbs == (4,)
    assert labels == [("climb tops (lower bound for cloudbase)",)]


def test_flight_summary_values(tmp_path: Path) -> None:
    from comp_prep.flights.processing import FlightResultSummary  # noqa: F401  (type only)

    _, _, phases = _phases(tmp_path, standard_flight())
    circling = sum(c.duration_s for c in phases.climbs)
    flown = phases.landing_s - phases.release_s
    assert 100 * circling / flown == pytest.approx(100 * 540 / (flown), abs=8)


def test_wind_from_circling_matches_the_simulated_wind(tmp_path: Path) -> None:
    _, _, phases = _phases(tmp_path, standard_flight(wind_kmh=20.0, wind_from_deg=250.0))
    winds = [c for c in phases.climbs if c.wind_kmh is not None]
    assert winds
    for climb in winds:
        assert climb.wind_kmh == pytest.approx(20.0, abs=3.0)
        assert climb.wind_from_deg is not None
        assert abs((climb.wind_from_deg - 250.0 + 180) % 360 - 180) < 12


def test_day_wind_counts_climbs_and_marks_weak_values(tmp_path: Path) -> None:
    _, _, phases = _phases(tmp_path, standard_flight(wind_kmh=20.0, wind_from_deg=250.0))
    winds = day_winds([DatedClimb(DAY, c) for c in phases.climbs])
    assert winds and all(w.n_climbs < 3 and w.weak for w in winds)
    assert all(abs(w.wind_kmh - 20.0) < 3.0 for w in winds)


def test_day_climb_tops_are_median_and_top_ten_percent(tmp_path: Path) -> None:
    _, _, phases = _phases(tmp_path, standard_flight())
    tops = day_climb_tops([DatedClimb(DAY, c) for c in phases.climbs])
    assert len(tops) == 1 and tops[0].n_climbs == 2 and tops[0].weak
    expected = sorted(c.top_m for c in phases.climbs)
    assert tops[0].median_top_m == pytest.approx(sum(expected) / 2)
    assert math.isfinite(tops[0].top10_m)


# AC8 - comparison page -------------------------------------------------------------------------


def test_compare_page_lists_chosen_flights_with_empty_seeyou_columns(inbox: Path) -> None:
    assert main(["flights", "--compare", "68F_AA.igc"]) == 0
    page = Path("data/flights/compare.html").read_text(encoding="utf-8")
    assert "68F_AA.igc" in page and "68F_BB.igc" not in page
    assert page.count("<input>") == 6 and "Pilot" not in page


def test_compare_with_unknown_flight_fails(inbox: Path) -> None:
    assert main(["flights", "--compare", "68F_ZZ.igc"]) == 1


# AC9 - safe re-runs, private, offline ----------------------------------------------------------


def test_rerun_replaces_results(inbox: Path) -> None:
    main(["flights"])
    main(["flights"])
    with duckdb.connect("data/flights/flights.duckdb", read_only=True) as con:
        assert con.execute("SELECT count(*) FROM flights").fetchone() == (2,)


def test_output_outside_data_is_refused(inbox: Path) -> None:
    assert main(["flights", "--out", "elsewhere"]) == 2


def test_flights_command_is_offline(inbox: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    assert main(["flights"]) == 0
