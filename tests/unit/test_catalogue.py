"""Spec 001 - competition catalogue from saved SoaringSpot pages. One test (or more) per AC."""

from __future__ import annotations

import socket
from datetime import date
from pathlib import Path

import duckdb
import pytest
from soaringspot_fixtures import (
    SLUG,
    Row,
    daily_html,
    igc_text,
    overview_html,
    pilots_html,
    task_html,
)

from comp_prep.catalogue.builder import GliderFilter, build_catalogue, missing_report
from comp_prep.catalogue.gliders import wingspan_m
from comp_prep.catalogue.igc_header import parse_igc_name
from comp_prep.catalogue.soaringspot import PageError, parse_page
from comp_prep.cli import main

OVERVIEW = overview_html(
    {
        "corsa": [
            ("15/08/2026", "task:10"),
            ("14/08/2026", "none"),
            ("13/08/2026", "task:9"),
            ("05/08/2026", "cancelled:1"),
        ],
        "club": [("15/08/2026", "task:10")],
    }
)
CORSA_10 = daily_html(
    "corsa",
    10,
    "2026-08-15",
    [
        Row("1.", "AA", "Pilot Alpha", "JS3 15m", flight_id="777-1"),
        Row("2.", "BB", "Pilot Bravo", "Ventus cM 17,6m towed", flight_id="777-2"),
        Row("3.", "CC", "Pilot Charlie", "Ventus-2c", flight_id="777-3"),
        Row(
            "4.",
            "DD",
            "Pilot Delta",
            "LS 8 15m",
            speed="",
            distance="210.50 km",
            points="300",
            flight_id="777-4",
        ),
        Row(
            "DNF",
            "EE",
            "Pilot Echo",
            "Discus-2a",
            speed="",
            distance="0.00 km",
            points="0",
            flight_id=None,
        ),
    ],
    comments=[("DD", "Outlanded on entry")],
)
CLUB_10 = daily_html(
    "club",
    10,
    "2026-08-15",
    [
        Row(
            "1.",
            "TT",
            "Pilot Tango",
            "LS 3",
            handicap="1.065",
            flight_id="777-9",
            penalty="Start altitude 13m above limit (13 penalty points)",
        )
    ],
    distance="267.08 km  /  423.44 km  (344.61 km)",
    task_info="Assigned Area Task, Maximum Points: 1000",
    turnpoints="009START9 - 044Barrea - 000RietiFin",
)
CANCELLED_1 = daily_html(
    "corsa",
    1,
    "2026-08-05",
    [Row("1.", "AA", "Pilot Alpha", "JS3 15m", flight_id="777-50")],
    title="Results for Corsa on 5 August 2026, Task cancelled",
)
PILOTS = pilots_html(
    [
        ("AA", "Pilot Alpha", "Club X", "JS3 15m", "Corsa", "115"),
        ("TT", "Pilot Tango", "Club Y", "LS 3", "Club", "1.065"),
    ]
)


def _competition(root: Path, files: dict[str, str]) -> Path:
    inbox = root / "data" / "inbox"
    for relative, content in files.items():
        path = inbox / "test-2026" / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return inbox


@pytest.fixture
def full_inbox(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return _competition(
        tmp_path,
        {
            "pages/overview.html": OVERVIEW,
            "pages/pilots.html": PILOTS,
            "pages/corsa10.html": CORSA_10,
            "pages/club10.html": CLUB_10,
            "pages/cancelled.html": CANCELLED_1,
            "pages/task10.html": task_html("corsa", 10, "2026-08-15"),
            "igc/68F_AA.igc": igc_text("150826", "JS3", "AA"),
        },
    )


# AC1 - competitions, classes and task days -------------------------------------------------


def test_overview_lists_every_class_and_day_including_no_task_and_cancelled() -> None:
    page = parse_page(OVERVIEW)
    assert page.contest is not None and page.contest.slug == SLUG and page.contest.year == 2026
    entries = {(e.class_slug, e.day): e for e in page.overview}
    assert len(entries) == 5
    assert entries[("corsa", date(2026, 8, 15))].task_number == 10
    assert entries[("corsa", date(2026, 8, 14))].no_task
    assert entries[("corsa", date(2026, 8, 5))].cancelled
    assert entries[("club", date(2026, 8, 15))].daily_path is not None


# AC2 - pilots -------------------------------------------------------------------------------------


def test_pilots_page_gives_class_cn_glider_and_handicap() -> None:
    pilots = parse_page(PILOTS).pilots
    assert [(p.cn, p.class_name, p.glider, p.handicap_raw) for p in pilots] == [
        ("AA", "Corsa", "JS3 15m", "115"),
        ("TT", "Club", "LS 3", "1.065"),
    ]


def test_handicaps_of_different_scales_are_stored_with_their_scale(full_inbox: Path) -> None:
    assert main(["catalogue", str(full_inbox), "--out", "data/catalogue"]) == 0
    with duckdb.connect("data/catalogue/catalogue.duckdb", read_only=True) as con:
        rows = con.execute(
            "SELECT cn, handicap_value, handicap_scale FROM results WHERE cn IN ('AA', 'TT') "
            "AND task_number = 10 ORDER BY cn"
        ).fetchall()
    assert rows == [("AA", 115.0, "index"), ("TT", 1.065, "factor")]


# AC3 - daily results ------------------------------------------------------------------------------


def test_daily_page_gives_task_and_every_flight_row() -> None:
    page = parse_page(CORSA_10)
    assert page.task_day is not None
    day = page.task_day
    assert (day.class_slug, day.task_number, day.day) == ("corsa", 10, date(2026, 8, 15))
    assert day.task_type == "Racing Task" and day.distance_km == pytest.approx(320.23)
    assert day.turnpoints == ("009START9", "062Roccaraso", "000RietiFin")
    assert day.result_status == "official" and not day.cancelled
    by_cn = {r.cn: r for r in page.results}
    assert by_cn["AA"].status == "finished" and by_cn["AA"].speed_kmh == pytest.approx(120.0)
    assert by_cn["AA"].igc_path == "/en_gb/download-contest-flight/777-1"
    assert by_cn["DD"].status == "not_finished" and by_cn["DD"].distance_km == pytest.approx(210.5)
    assert by_cn["DD"].notes == ("Outlanded on entry",)
    assert by_cn["EE"].status == "did_not_fly" and by_cn["EE"].igc_path is None


def test_aat_distance_gives_nominal_min_and_max_and_penalty_note() -> None:
    page = parse_page(CLUB_10)
    assert page.task_day is not None
    day = page.task_day
    assert day.task_type == "Assigned Area Task"
    assert (day.distance_km, day.distance_min_km, day.distance_max_km) == (344.61, 267.08, 423.44)
    assert page.results[0].notes == ("Start altitude 13m above limit (13 penalty points)",)


def test_cancelled_task_is_recorded_and_left_out_of_flight_counts(full_inbox: Path) -> None:
    catalogue = build_catalogue(full_inbox)
    assert catalogue.task_days[(SLUG, "corsa", 1)].cancelled
    assert all(key.day != date(2026, 8, 5) for key in catalogue.flights())


def test_task_page_gives_coordinates_in_degrees_and_notes() -> None:
    detail = parse_page(task_html("corsa", 10, "2026-08-15")).task_detail
    assert detail is not None
    start = detail.points[0]
    # 4222.250N 01259.617E in the organisers' turnpoint file
    assert start.lat_deg == pytest.approx(42.37083, abs=1e-4)
    assert start.lon_deg == pytest.approx(12.99362, abs=1e-4)
    assert start.zone == "Line 10.00 km"
    assert detail.qnh_hpa == 1014
    assert "Minimum altitude when crossing Finish Ring: 600m AMSL" in detail.notes


# AC4 - checklist of missing pages -----------------------------------------------------------------


def test_missing_page_lists_unsaved_daily_pages_as_links(full_inbox: Path) -> None:
    assert main(["catalogue", str(full_inbox)]) == 0
    page = Path("data/catalogue/missing.html").read_text(encoding="utf-8")
    assert (
        f"https://www.soaringspot.com/en_gb/{SLUG}/results/corsa/task-9-on-2026-08-13/daily" in page
    )
    assert "task-10-on-2026-08-15/daily" not in page  # saved already
    assert "task-1-on-2026-08-05/daily" not in page  # cancelled
    assert "Pilot" not in page  # no names in the checklist


def test_one_task_page_covers_classes_that_flew_the_same_task(full_inbox: Path) -> None:
    catalogue = build_catalogue(full_inbox)
    missing = missing_report(catalogue, GliderFilter(None))
    # Club flew a different task (other turnpoints), so only its Task page is still wanted.
    assert [(e.class_slug, e.task_number) for e in missing.task_pages] == [("club", 10)]


# AC5 - summary ------------------------------------------------------------------------------------


def test_summary_prints_counts_and_no_names(
    full_inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["catalogue", str(full_inbox)])
    out = capsys.readouterr().out
    assert "Competitions: 1" in out
    assert "3 class-days with saved results (1 of them cancelled), 5 flights" in out
    assert "Still missing: 1 daily results pages" in out
    assert "Pilot" not in out


# AC6 - re-running is safe and deterministic -------------------------------------------------------


def test_rerun_with_more_pages_adds_without_duplicates(full_inbox: Path) -> None:
    main(["catalogue", str(full_inbox)])
    main(["catalogue", str(full_inbox)])
    with duckdb.connect("data/catalogue/catalogue.duckdb", read_only=True) as con:
        first = con.execute("SELECT count(*) FROM results").fetchone()
    corsa_9 = daily_html("corsa", 9, "2026-08-13", [Row("1.", "AA", "Pilot Alpha", "JS3 15m")])
    (full_inbox / "test-2026" / "pages" / "corsa9.html").write_text(corsa_9, encoding="utf-8")
    main(["catalogue", str(full_inbox)])
    with duckdb.connect("data/catalogue/catalogue.duckdb", read_only=True) as con:
        second = con.execute("SELECT count(*) FROM results").fetchone()
    assert first == (7,) and second == (8,)


# AC7 - bad pages are reported, not hidden ---------------------------------------------------------


def test_cloudflare_page_and_foreign_files_are_listed_and_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    inbox = _competition(
        tmp_path,
        {
            "pages/overview.html": OVERVIEW,
            "pages/challenge.html": "<html><title>Just a moment...</title></html>",
            "pages/random.html": "<html><body>hello</body></html>",
            "pages/notes.txt": "not a page",
        },
    )
    assert main(["catalogue", str(inbox)]) == 1
    out = capsys.readouterr().out
    assert "SKIPPED 3 file(s)" in out
    assert "challenge.html: this is the Cloudflare" in out
    assert "random.html: no SoaringSpot competition header" in out
    assert "notes.txt: not a saved web page" in out
    assert "Competitions: 1" in out  # the good page was still read


def test_results_table_with_missing_columns_is_rejected() -> None:
    broken = daily_html("corsa", 3, "2026-08-07", [], headers=["#", "CN", "Contestant"])
    with pytest.raises(PageError, match="missing the columns"):
        parse_page(broken)


def test_unused_soaringspot_page_is_a_notice_not_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    news = OVERVIEW.split("<h2>")[0] + "<p>News</p></div></body></html>"
    inbox = _competition(tmp_path, {"pages/overview.html": OVERVIEW, "pages/news.html": news})
    assert main(["catalogue", str(inbox)]) == 0
    assert "news.html: a SoaringSpot page the catalogue does not use" in capsys.readouterr().out


# AC8 - data stays private -------------------------------------------------------------------------


def test_output_outside_data_folder_is_refused(full_inbox: Path) -> None:
    assert main(["catalogue", str(full_inbox), "--out", "elsewhere"]) == 2
    assert not Path("elsewhere").exists()


def test_all_outputs_are_written_under_data(full_inbox: Path) -> None:
    main(["catalogue", str(full_inbox)])
    created = {p.relative_to(Path.cwd()).parts[0] for p in Path.cwd().rglob("*") if p.is_file()}
    assert created == {"data"}


# AC9 - offline ------------------------------------------------------------------------------------


def test_catalogue_makes_no_network_requests(
    full_inbox: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    assert main(["catalogue", str(full_inbox)]) == 0


# AC10 - flight logs matched to the catalogue ------------------------------------------------------


def test_igc_file_is_matched_by_soaringspot_name_and_header(full_inbox: Path) -> None:
    catalogue = build_catalogue(full_inbox)
    assert [(m.key.cn, m.key.day, m.warning) for m in catalogue.igc_matches] == [
        ("AA", date(2026, 8, 15), None)
    ]
    missing = missing_report(catalogue, GliderFilter(None))
    assert ("AA", date(2026, 8, 15)) not in {(k.cn, k.day) for k, _ in missing.flight_logs}
    assert {k.cn for k, _ in missing.flight_logs} == {"BB", "CC", "DD", "TT"}


def test_igc_with_empty_competition_id_is_matched_from_the_file_name(full_inbox: Path) -> None:
    igc = full_inbox / "test-2026" / "igc" / "68F_DD.igc"
    igc.write_text(igc_text("150826", "LS 8", ""), encoding="utf-8")
    catalogue = build_catalogue(full_inbox)
    assert "DD" in {m.key.cn for m in catalogue.igc_matches}


@pytest.mark.parametrize(
    ("file_name", "content", "reason"),
    [
        ("flight.igc", igc_text("150826", "JS3", "AA"), "file name is not SoaringSpot's"),
        ("68F_ZZ.igc", igc_text("150826", "JS3", "ZZ"), "no result for ZZ on 2026-08-15"),
        ("68E_AA.igc", igc_text("150826", "JS3", "AA"), "the file name says 2026-08-14"),
        ("58F_AA.igc", igc_text("150825", "JS3", "AA"), "does not fit 2026"),
        ("68F_BB.igc", "garbage", "not an IGC file"),
    ],
)
def test_igc_files_that_cannot_be_matched_are_listed_not_guessed(
    full_inbox: Path, file_name: str, content: str, reason: str
) -> None:
    (full_inbox / "test-2026" / "igc" / file_name).write_text(content, encoding="utf-8")
    catalogue = build_catalogue(full_inbox)
    problems = {p.file.rsplit("/", 1)[-1]: p.reason for p in catalogue.problems}
    assert reason in problems[file_name]
    assert file_name not in {m.file.rsplit("/", 1)[-1] for m in catalogue.igc_matches}


def test_logger_glider_and_cn_differences_are_notes_not_rejections(full_inbox: Path) -> None:
    # Real data: loggers often carry another CN ("5" for "I5") or a free-text glider name.
    (full_inbox / "test-2026" / "igc" / "68F_CC.igc").write_text(
        igc_text("150826", "Ventus2/15m", "XX"), encoding="utf-8"
    )
    catalogue = build_catalogue(full_inbox)
    match = next(m for m in catalogue.igc_matches if m.key.cn == "CC")
    assert match.warning is None
    assert match.notes == ("logger competition number XX", "logger glider name Ventus2/15m")
    assert not any("68F_CC" in p.file for p in catalogue.problems)


def test_soaringspot_igc_names_decode_month_and_day() -> None:
    name = parse_igc_name("724dbda8-68F_TM.igc")
    assert name is not None
    assert name.to_date(2026) == date(2026, 8, 15) and name.cn == "TM"
    assert parse_igc_name("6CV_X1.igc") is not None
    assert parse_igc_name("random.igc") is None


# AC11 - filter by glider --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("glider", "span"),
    [
        ("JS3 15m", 15.0),
        ("LS 3", 15.0),
        ("LS 3-a", 15.0),
        ("Ventus-2ax", 15.0),
        ("Discus CS WL", 15.0),
        ("LAK 17B FES Mini", 15.0),
        ("Ventus cM 17,6m towed", 17.6),
        ("ASH 25E 26,4m 790kg", 26.4),
        ("Arcus 20 M", 20.0),
        ("ASH 26E", 18.0),
        ("Antares 18T", 18.0),
        ("Ventus-2c", None),
        ("ASW 20 L", None),
        ("JS1B EVO", None),
    ],
)
def test_wingspan_is_read_from_the_name_or_left_unknown(glider: str, span: float | None) -> None:
    assert wingspan_m(glider) == span


def test_wingspan_filter_limits_counts_and_lists_unknown_gliders(
    full_inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["catalogue", str(full_inbox), "--wingspan", "15"])
    out = capsys.readouterr().out
    assert "(flights limited to 15 m gliders)" in out
    assert "3 flights" in out  # AA, DD (corsa) and TT (club); BB is 17.6 m, CC unknown
    assert "please classify): Ventus-2c" in out
    missing = missing_report(build_catalogue(full_inbox), GliderFilter(15.0))
    assert {k.cn for k, _ in missing.flight_logs} == {"DD", "TT"}


# Review round 1 - regression tests -----------------------------------------------------


def _expect_problem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page: str, reason: str
) -> None:
    monkeypatch.chdir(tmp_path)
    inbox = _competition(tmp_path, {"pages/overview.html": OVERVIEW, "pages/bad.html": page})
    catalogue = build_catalogue(inbox)
    problems = {p.file.rsplit("/", 1)[-1]: p.reason for p in catalogue.problems}
    assert reason in problems["bad.html"]
    assert catalogue.overview  # the good page was still read


@pytest.mark.parametrize(
    ("page", "reason"),
    [
        (OVERVIEW.replace("15/08/2026", "2026-08-15", 1), "not in the expected format"),
        (OVERVIEW.replace("task-9-on-2026-08-13", "task-9-on-2026-13-45"), "not in the expected"),
        (
            pilots_html([("AA", "Pilot Alpha", "Club X", "JS3", "Corsa", "115")]).replace(
                "<td>115</td>", ""
            ),
            "fewer cells than the header",
        ),
        (pilots_html([]), "pilots table has no rows"),
        (daily_html("corsa", 9, "2026-08-13", []), "results table has no rows"),
        (
            daily_html("corsa", 9, "2026-08-13", [Row("1.", "AA", "P", "JS3 15m")], turnpoints=""),
            "task description",
        ),
        (
            daily_html(
                "corsa",
                9,
                "2026-08-13",
                [Row("1.", "AA", "P", "JS3 15m"), Row("2.", "AA", "Q", "JS3 15m")],
            ),
            "repeated competition number",
        ),
        (
            daily_html("corsa", 9, "2026-08-13", [Row("1.", "AA", "P", "JS3 15m", points="lots")]),
            "unreadable points",
        ),
        (CORSA_10.replace('class="result-daily"', 'class="results-new"'), "table the tool cannot"),
        (
            task_html("corsa", 10, "2026-08-15")
            .replace('"qnh": 1014', '"qnh": Infinity')
            .replace("<tr><td>009START9</td>", "<tr></tr><tr><td>009START9</td>"),
            "empty row",
        ),
    ],
)
def test_malformed_pages_are_reported_by_name_and_the_rest_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page: str, reason: str
) -> None:
    _expect_problem(tmp_path, monkeypatch, page, reason)


def test_non_finite_qnh_is_left_empty_not_crashing() -> None:
    page = task_html("corsa", 10, "2026-08-15").replace('"qnh": 1014', '"qnh": Infinity')
    detail = parse_page(page).task_detail
    assert detail is not None and detail.qnh_hpa is None


def test_negative_points_are_kept() -> None:
    page = daily_html("corsa", 9, "2026-08-13", [Row("1.", "AA", "P", "JS3 15m", points="-25")])
    assert parse_page(page).results[0].points == -25


def test_overview_daily_link_to_another_site_is_rejected() -> None:
    page = OVERVIEW.replace(
        f'href="/en_gb/{SLUG}/results/corsa/task-9-on-2026-08-13/daily"', 'href="@evil.example/x"'
    )
    with pytest.raises(PageError):
        parse_page(page)


def test_saving_the_same_pilots_page_twice_does_not_duplicate(full_inbox: Path) -> None:
    (full_inbox / "test-2026" / "pages" / "pilots-copy.html").write_text(PILOTS, encoding="utf-8")
    assert len(build_catalogue(full_inbox).pilots) == 2


def test_a_different_second_copy_of_a_results_page_is_reported(full_inbox: Path) -> None:
    other = CORSA_10.replace("Official results", "Provisional results").replace(
        "120.00 km/h", "119.00 km/h"
    )
    (full_inbox / "test-2026" / "pages" / "zz-corsa10.html").write_text(other, encoding="utf-8")
    problems = [p.reason for p in build_catalogue(full_inbox).problems]
    assert any("second, different copy" in p for p in problems)


def test_same_cn_with_different_gliders_in_two_classes_is_not_merged(full_inbox: Path) -> None:
    club_aa = daily_html(
        "club",
        10,
        "2026-08-15",
        [
            Row("1.", "TT", "Pilot Tango", "LS 3", handicap="1.065"),
            Row("2.", "AA", "Someone Else", "ASK 21", handicap="0.9"),
        ],
        distance="267.08 km  /  423.44 km  (344.61 km)",
        turnpoints="009START9 - 000RietiFin",
        task_info="Assigned Area Task",
    )
    (full_inbox / "test-2026" / "pages" / "club10.html").write_text(club_aa, encoding="utf-8")
    catalogue = build_catalogue(full_inbox)
    assert all(k.cn != "AA" or k.day != date(2026, 8, 15) for k in catalogue.flights())
    assert any("cannot be told apart" in p.reason for p in catalogue.problems)


def test_a_second_flight_log_for_the_same_flight_is_reported(full_inbox: Path) -> None:
    (full_inbox / "test-2026" / "igc" / "copy_68F_AA.igc").write_text(
        igc_text("150826", "JS3", "AA"), encoding="utf-8"
    )
    catalogue = build_catalogue(full_inbox)
    assert len(catalogue.igc_matches) == 1
    assert any("second flight log" in p.reason for p in catalogue.problems)


def test_task_cancelled_only_in_the_overview_is_still_left_out(full_inbox: Path) -> None:
    title_without_flag = CANCELLED_1.replace(", Task cancelled", "").replace(
        "Results for", "Official results for"
    )
    (full_inbox / "test-2026" / "pages" / "cancelled.html").write_text(
        title_without_flag, encoding="utf-8"
    )
    catalogue = build_catalogue(full_inbox)
    assert all(key.day != date(2026, 8, 5) for key in catalogue.flights())


def test_flights_table_merges_classes_and_results_carry_the_flight_id(full_inbox: Path) -> None:
    main(["catalogue", str(full_inbox)])
    with duckdb.connect("data/catalogue/catalogue.duckdb", read_only=True) as con:
        flights = con.execute("SELECT count(*) FROM flights").fetchone()
        linked = con.execute(
            "SELECT count(*) FROM results r JOIN flights f USING (flight_id)"
        ).fetchone()
        scales = con.execute("SELECT DISTINCT handicap_scale FROM pilots ORDER BY 1").fetchall()
    assert flights == (5,) and linked == (5,)
    assert scales == [("factor",), ("index",)]


def test_summary_shows_task_days_per_class(
    full_inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["catalogue", str(full_inbox)])
    out = capsys.readouterr().out
    assert "Corsa: 2 task days, 1 cancelled, 1 without task; 2 daily pages saved" in out


def test_files_outside_the_expected_folders_are_mentioned(
    full_inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (full_inbox / "test-2026" / "loose.html").write_text(OVERVIEW, encoding="utf-8")
    main(["catalogue", str(full_inbox)])
    assert "loose.html: not inside pages/, igc/ or downloads/" in capsys.readouterr().out


@pytest.mark.parametrize(
    "glider",
    [
        "LS 3-17",
        "LS 8-18",
        "LS8-18",
        "LS 8-s",
        "LS6-c18",
        "ASW 27-18",
        "ASW 20 CL",
        "JS3 15/18m",
        "Etap",
    ],
)
def test_span_variants_are_not_counted_as_15_m(glider: str) -> None:
    assert wingspan_m(glider) != 15.0
    assert wingspan_m(glider) is None


# PO decision 2026-11-29 (option A): the class decides the span when the name is unclear --------


def _flight_span_of(inbox: Path, cn: str) -> tuple[float | None, str]:
    from comp_prep.catalogue.builder import flight_span

    catalogue = build_catalogue(inbox)
    results = next(r for k, r in catalogue.flights().items() if k.cn == cn)
    return flight_span(catalogue, results)


def _page(cls: str, glider: str, cn: str = "VV") -> str:
    return daily_html(cls, 2, "2026-08-06", [Row("1.", cn, "Pilot Victor", glider)])


def test_span_variant_in_a_15m_class_counts_as_15_m(full_inbox: Path) -> None:
    page = _page("15m-trials", "LS 8-18")
    (full_inbox / "test-2026" / "pages" / "trials2.html").write_text(page, encoding="utf-8")
    assert _flight_span_of(full_inbox, "VV") == (15.0, "class")


def test_span_variant_in_a_mixed_class_stays_unknown(full_inbox: Path) -> None:
    page = _page("corsa", "LS 8-18")
    (full_inbox / "test-2026" / "pages" / "corsa2.html").write_text(page, encoding="utf-8")
    assert _flight_span_of(full_inbox, "VV") == (None, "unknown")


def test_explicit_span_in_the_name_beats_the_club_class(full_inbox: Path) -> None:
    page = _page("club", "DG 600 17m")
    (full_inbox / "test-2026" / "pages" / "club2.html").write_text(page, encoding="utf-8")
    assert _flight_span_of(full_inbox, "VV") == (17.0, "name")


def test_flight_in_corsa_and_15m_trials_uses_the_trials_class(full_inbox: Path) -> None:
    pages = full_inbox / "test-2026" / "pages"
    pages.joinpath("corsa2.html").write_text(_page("corsa", "Ventus-2c"), encoding="utf-8")
    pages.joinpath("trials2.html").write_text(_page("15m-trials", "Ventus-2c"), encoding="utf-8")
    assert _flight_span_of(full_inbox, "VV") == (15.0, "class")


def test_15m_class_beats_an_explicit_longer_span_in_the_name(full_inbox: Path) -> None:
    page = _page("15m-trials", "JS3 18m")
    (full_inbox / "test-2026" / "pages" / "trials2.html").write_text(page, encoding="utf-8")
    assert _flight_span_of(full_inbox, "VV") == (15.0, "class")


def test_club_class_is_only_a_fallback_for_unclear_names(full_inbox: Path) -> None:
    page = _page("club", "LS 3-17")
    (full_inbox / "test-2026" / "pages" / "club2.html").write_text(page, encoding="utf-8")
    assert _flight_span_of(full_inbox, "VV") == (15.0, "class")


# Bug 2026-11-29 (PO's first run on the Mac): empty competition folders crashed the write -------


def test_empty_competition_folders_build_an_empty_catalogue(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    for name in ("cim-2026", "ccr-2026"):
        (tmp_path / "data" / "inbox" / name).mkdir(parents=True)
    assert main(["catalogue"]) == 0
    out = capsys.readouterr().out
    assert "Competitions: 0" in out
    assert Path("data/catalogue/catalogue.duckdb").is_file()
    assert (tmp_path / "data" / "inbox" / "cim-2026" / "pages").is_dir()


# Real data 2026-11-29: practice days ("practice-1-on-...") ------------------------------------


def test_practice_day_is_read_and_kept_out_of_result_statistics(full_inbox: Path) -> None:
    practice = daily_html("corsa", 1, "2026-08-04", [Row("1.", "AA", "Pilot Alpha", "JS3 15m")])
    practice = practice.replace("task-1-on-2026-08-04", "practice-1-on-2026-08-04")
    (full_inbox / "test-2026" / "pages" / "practice.html").write_text(practice, encoding="utf-8")
    catalogue = build_catalogue(full_inbox)
    assert not catalogue.problems
    assert catalogue.task_days[(SLUG, "corsa", -1)].day == date(2026, 8, 4)
    assert all(key.day != date(2026, 8, 4) for key in catalogue.flights())


# PO decision 2026-11-29: missing daily pages only for started classes ------------------------


def test_classes_without_saved_daily_pages_are_listed_once_not_day_by_day(
    full_inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    overview = overview_html(
        {
            "corsa": [("15/08/2026", "task:10"), ("13/08/2026", "task:9")],
            "open": [("15/08/2026", "task:10"), ("13/08/2026", "task:9")],
        }
    )
    (full_inbox / "test-2026" / "pages" / "overview.html").write_text(overview, encoding="utf-8")
    (full_inbox / "test-2026" / "pages" / "club10.html").unlink()
    catalogue = build_catalogue(full_inbox)
    missing = missing_report(catalogue, GliderFilter(None))
    assert [(e.class_slug, e.task_number) for e in missing.daily_pages] == [("corsa", 9)]
    assert missing.not_started == {SLUG: ["Open"]}
    main(["catalogue", str(full_inbox)])
    assert "Classes not started in Test Cup 2026: Open" in capsys.readouterr().out
    assert "Not started in Test Cup 2026: Open" in Path("data/catalogue/missing.html").read_text()
