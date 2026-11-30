"""Spec 004 AC4-AC5: card warnings and the `comp-prep cards` command, end to end. Synthetic."""

from __future__ import annotations

import csv
import io
from datetime import date
from pathlib import Path

import pytest
from geo_fixtures import HOME, OPENAIR, TP, FakeHost, cup, tile_bytes

from comp_prep.cards.airspace import Limit, Zone
from comp_prep.cards.card import make_card
from comp_prep.cards.observed import Crossing, Observed
from comp_prep.cards.report import write_csv
from comp_prep.cards.run import run_cards
from comp_prep.cards.safe_height import PointResult, Reach, SectionResult
from comp_prep.cards.sections import Section
from comp_prep.cards.settings import Settings, read_settings
from comp_prep.cli import main
from comp_prep.geo.run import run_geo
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable

ROOT = Path(__file__).resolve().parents[2]
SECTIONS_HEADER = "name,start_lat,start_lon,end_lat,end_lon,corridor_km,notes\n"


def _field(name: str, **kw: object) -> SafeLandable:
    values: dict[str, object] = {
        "name": name, "code": name, "kind": "outlanding field", "lat_deg": 42.5,
        "lon_deg": 12.5, "elevation_m": 400.0, "terrain_m": 400.0, "runway_dir_deg": None,
        "runway_length_m": None, "warnings": [], "source": "organisers", "basis": CHECKED_BY_PO,
        "colour": None, "emergency_only": False, "rating_note": "",
    }  # fmt: skip
    values.update(kw)
    return SafeLandable(**values)  # type: ignore[arg-type]


def _section(name: str = "Test") -> Section:
    return Section(2, name, 42.40, 12.5, 42.45, 12.5, 3.0, "")


def _result(field: SafeLandable, height: float, *, none_at_end: bool = False) -> SectionResult:
    reach = Reach(field, height, "arrival")
    points = [
        PointResult(42.40, 12.5, 0.0, reach, reach),
        PointResult(42.45, 12.5, 5560.0, None if none_at_end else reach, reach),
    ]
    return SectionResult(_section(), points, 29.6, 15.0)


def _observed(*entries: float, n: int | None = None) -> Observed:
    crossings = [Crossing(f"c|2026-08-0{i}|X{i}", date(2026, 8, i + 1), e, e + 300, 100.0)
                 for i, e in enumerate(entries)]  # fmt: skip
    count = len(crossings) if n is None else n
    return Observed(crossings, count, count, None, None, count < 5, {})


def _settings() -> Settings:
    return read_settings(ROOT / "sections" / "assumptions.toml")


# --- AC4: warnings --------------------------------------------------------------------------


def test_pilots_entering_below_the_safe_height_are_a_warning() -> None:
    card = make_card(_result(_field("F"), 1231.0), _observed(1100, 1500, 1050), [], _settings())
    assert card.result.min_safe_m_msl == 1240
    assert any("2 of 3 15 m pilots entered below" in w and "lowest 1050 m" in w
               for w in card.warnings)  # fmt: skip


def test_rated_field_not_checked_by_you_and_kat_b_caution_are_warnings() -> None:
    rated = _field("CAMPO", basis="rated by streckenflug.at 2021 (Kat B), not checked by you",
                   colour="yellow", rating_note="Vorsicht! Feld, Breite 50m",
                   warnings=["old rating: rated in 2008; the field may have changed"])  # fmt: skip
    card = make_card(_result(rated, 1200.0), _observed(), [], _settings())
    text = " | ".join(card.warnings)
    assert "not checked by you" in text and "Kat B (caution): Vorsicht! Feld" in text
    assert "old rating" in text


def test_no_safe_glide_part_of_the_crossing_is_a_warning_and_no_number() -> None:
    card = make_card(_result(_field("F"), 1200.0, none_at_end=True), _observed(), [], _settings())
    assert card.result.min_safe_m_msl is None
    assert card.warnings[0].startswith("NO SAFE GLIDE from 5.6 km to 5.6 km")


def test_crossing_without_15_m_flights_says_no_data_and_few_flights_say_weak() -> None:
    none = make_card(_result(_field("F"), 1200.0), _observed(), [], _settings())
    few = make_card(_result(_field("F"), 1200.0), _observed(1500, 1600), [], _settings())
    assert any("No 15 m flights" in w for w in none.warnings)
    assert any("only 2 flight(s): weak" in w for w in few.warnings)


def test_airspace_limit_near_the_band_is_a_pressure_warning() -> None:
    square = [(42.0, 12.0), (42.0, 13.0), (43.0, 13.0), (43.0, 12.0)]
    zone = Zone("SECTOR B", square, [Limit("SECTOR B", "floor", "2900m AMSL", 2900.0)])
    card = make_card(_result(_field("F"), 2700.0), _observed(), [zone], _settings())
    assert any("SECTOR B floor 2900m AMSL" in w and "150 m higher" in w for w in card.warnings)


def test_spreadsheet_formulas_in_names_are_neutralised_in_the_csv(tmp_path: Path) -> None:
    result = _result(_field("=HYPERLINK(1)"), 1200.0)
    card = make_card(result, _observed(), [], _settings())
    write_csv([card], _settings(), tmp_path / "c.csv")
    assert ",'=HYPERLINK(1)," in (tmp_path / "c.csv").read_text("utf-8-sig")


# --- AC5: the command end to end ------------------------------------------------------------


@pytest.fixture
def project(tmp_path: Path) -> Path:
    downloads = tmp_path / "data" / "inbox" / "cim-2026" / "downloads"
    downloads.mkdir(parents=True)
    (downloads / "TP.cup").write_text(cup(HOME, TP), encoding="utf-8")
    (downloads / "AS.txt").write_text(OPENAIR, encoding="utf-8")
    checked = tmp_path / "landables" / "checked.csv"
    host = FakeHost({(42, 12): tile_bytes(42, 12)})
    kw = {"inbox": tmp_path / "data" / "inbox", "out": tmp_path / "data" / "geo",
          "checked_path": checked, "cup": None, "airspace": None, "offline": False,
          "terrain_dir": tmp_path / "data" / "terrain", "fetch": host}  # fmt: skip
    run_geo(**kw)  # type: ignore[arg-type]
    text = checked.read_text("utf-8-sig").replace(",no,,,", ",yes,2026-11-30,ok,")
    checked.write_text(text, encoding="utf-8")
    run_geo(**kw)  # type: ignore[arg-type]
    return tmp_path


def _run_cards(project: Path, sections: str) -> int:
    path = project / "sections.csv"
    path.write_text(SECTIONS_HEADER + sections, encoding="utf-8")
    return run_cards(
        sections_path=path,
        settings_path=ROOT / "sections" / "assumptions.toml",
        geo_db=project / "data" / "geo" / "geo.duckdb",
        checked_path=project / "landables" / "checked.csv",
        flights_db=project / "data" / "flights" / "flights.duckdb",
        inbox=project / "data" / "inbox",
        terrain_dir=project / "data" / "terrain",
        out=project / "data" / "cards",
    )


def test_command_writes_printable_cards_and_csv(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run_cards(project, "Near home,42.40,12.80,42.45,12.80,3,draft\n")

    assert code == 1  # no flight data here: headwind is only the minimum, so incomplete
    out = capsys.readouterr().out
    assert "Near home: minimum safe" in out and "headwind: no wind data yet" in out
    assert "WARNING: headwind is only the minimum" in out
    page = (project / "data/cards/cards.html").read_text("utf-8")
    assert "GPS height above sea level, as on your LX9070" in page
    assert "150 m above the terrain" in page and "Copernicus" in page
    text = (project / "data/cards/cards.csv").read_text("utf-8-sig")
    near = list(csv.reader(io.StringIO(text)))[1]
    assert near[0] == "Near home" and near[8] == "HOME" and near[4] == "no data"
    assert int(near[2]) % 10 == 0 and int(near[2]) > 400 + 300 + 30
    assert "arrival 300 m; terrain +150 m; GPS +30 m" in near[11]
    assert "Headwind is only the 15 km/h minimum" in near[12]
    assert page.count('class="assumptions"') == 1  # on the card itself


def test_rerun_gives_the_same_cards(project: Path) -> None:
    _run_cards(project, "Near home,42.40,12.80,42.45,12.80,3,\n")
    first = (project / "data/cards/cards.csv").read_bytes()
    _run_cards(project, "Near home,42.40,12.80,42.45,12.80,3,\n")
    assert (project / "data/cards/cards.csv").read_bytes() == first


def test_crossing_over_unknown_terrain_is_no_safe_glide_and_the_run_says_so(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = _run_cards(project, "Unknown,41.40,12.50,41.45,12.50,3,\n")  # tile N41 not loaded

    assert code == 1
    assert "Unknown: minimum safe NO SAFE GLIDE" in capsys.readouterr().out
    assert "NO SAFE GLIDE" in (project / "data/cards/cards.csv").read_text("utf-8-sig")


def test_card_under_an_airspace_floor_warns(project: Path) -> None:
    # Inside SECTOR B (floor 2900 m AMSL); HOME is ~55 km away, so the band is near 2900 m.
    _run_cards(project, "Sector,42.20,12.20,42.25,12.20,3,\n")
    assert "SECTOR B floor 2900m AMSL" in (project / "data/cards/cards.csv").read_text("utf-8-sig")


def test_outdated_geo_database_stops_the_cards(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    checked = project / "landables" / "checked.csv"
    checked.write_text(checked.read_text("utf-8-sig") + "\n", encoding="utf-8")
    assert _run_cards(project, "Near home,42.40,12.80,42.45,12.80,3,\n") == 2
    assert "run `comp-prep geo` again" in capsys.readouterr().out


def test_bad_crossings_file_stops_with_the_line(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run_cards(project, "Bad,42.40,12.80,abc,12.80,3,\n") == 2
    assert "line 2" in capsys.readouterr().out


def test_cards_command_refuses_to_write_outside_data(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["cards", "--out", str(tmp_path / "elsewhere")]) == 2
    assert "Refusing to write outside" in capsys.readouterr().out


# --- Review round 1 -------------------------------------------------------------------------


def test_kat_c_lowest_height_is_shown_as_emergency_only() -> None:
    green = _field("GREEN")
    red = _field("RED", emergency_only=True, colour="red")
    points = [PointResult(42.40, 12.5, 0.0, Reach(green, 1500.0, "arrival"),
                          Reach(red, 1100.0, "arrival"))]  # fmt: skip
    result = SectionResult(_section(), points, 29.6, 15.0)
    card = make_card(result, _observed(), [], _settings())
    assert any("Lowest height counting emergency-only (Kat C) fields: 1100 m" in w
               and "never a plan" in w for w in card.warnings)  # fmt: skip


def test_airspace_limit_near_the_top_of_the_band_but_far_from_the_minimum_warns() -> None:
    square = [(42.0, 12.0), (42.0, 13.0), (43.0, 13.0), (43.0, 12.0)]
    zone = Zone("TMA", square, [Limit("TMA", "floor", "FL95", 2896.0)])
    observed = Observed([], 6, 4, 2300.0, 2700.0, False, {})
    card = make_card(_result(_field("F"), 1500.0), observed, [zone], _settings())
    assert any("TMA floor FL95" in w for w in card.warnings)


def test_weak_observed_values_are_greyed_on_the_page(tmp_path: Path) -> None:
    from comp_prep.cards.report import write_html

    observed = Observed([], 2, 2, 2100.0, 2500.0, True, {})
    card = make_card(_result(_field("F"), 1500.0), observed, [], _settings())
    write_html([card], _settings(), "test wind", tmp_path / "c.html")
    page = (tmp_path / "c.html").read_text("utf-8")
    assert '<span class="weak">2100 m (weak)</span>' in page
    assert '<span class="weak">2500 m (weak)</span>' in page


def test_missing_terrain_is_a_warning_on_the_card() -> None:
    reach = Reach(_field("F"), 1500.0, "arrival")
    points = [PointResult(42.40, 12.5, 0.0, reach, reach, terrain_unknown=True)]
    card = make_card(SectionResult(_section(), points, 29.6, 15.0), _observed(), [], _settings())
    assert any(w.startswith("Terrain data is missing") for w in card.warnings)


def test_cards_command_refuses_to_write_into_the_committed_inbox(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["cards", "--out", "data/inbox/x/pages"]) == 2
    assert "data/inbox/" in capsys.readouterr().out


def test_unreadable_geo_database_is_a_clear_error(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (project / "data" / "geo" / "geo.duckdb").write_bytes(b"not a database")
    assert _run_cards(project, "Near home,42.40,12.80,42.45,12.80,3,\n") == 2
    assert "cannot be read" in capsys.readouterr().out


# --- PO feedback 2026-11-30: lines in Google Earth, diagnosis, resolved duplicates ----------


def test_resolved_duplicate_is_not_shown_on_the_card() -> None:
    rieti = _field("RIETI", warnings=["duplicate (resolved): checked by you; the twin is not used",
                                      "warning words: NARROW"])  # fmt: skip
    card = make_card(_result(rieti, 1200.0), _observed(), [], _settings())
    assert not any("duplicate" in w for w in card.warnings)
    assert any("NARROW" in w for w in card.warnings)


def test_crossings_go_to_google_earth_and_come_back_moved(tmp_path: Path) -> None:
    from comp_prep.cards.kml import lines_from_kml, merge_lines, write_kml

    sections = [_section("Ridge A"), Section(3, "Ridge B", 42.5, 12.6, 42.6, 12.6, 4.0, "keep me")]
    path = tmp_path / "crossings.kml"
    write_kml(sections, path)
    edited = path.read_text("utf-8").replace("12.600000,42.600000", "12.700000,42.650000")
    edited = edited.replace("</Document>", "<Placemark><name>New pass</name><LineString>"
                            "<coordinates>12.9,42.3,0 12.95,42.35,0 13.0,42.4,0</coordinates>"
                            "</LineString></Placemark></Document>")  # fmt: skip
    path.write_text(edited, encoding="utf-8")

    text, notes = merge_lines(sections, lines_from_kml(path))

    rows = list(csv.DictReader(io.StringIO(text)))
    assert [r["name"] for r in rows] == ["Ridge A", "Ridge B", "New pass"]
    assert (rows[1]["end_lat"], rows[1]["end_lon"]) == ("42.650000", "12.700000")
    assert rows[1]["corridor_km"] == "4" and rows[1]["notes"] == "keep me"
    assert (rows[2]["start_lat"], rows[2]["end_lon"]) == ("42.300000", "13.000000")  # first, last
    assert rows[2]["corridor_km"] == "3"  # new crossings get a 3 km corridor
    assert notes == ["moved 'Ridge B'", "added 'New pass'"]


def test_crossing_missing_from_the_file_is_kept_and_reported(tmp_path: Path) -> None:
    from comp_prep.cards.kml import lines_from_kml, merge_lines, write_kml

    path = tmp_path / "c.kml"
    write_kml([_section("Ridge A")], path)
    text, notes = merge_lines([_section("Ridge A"), _section("Ridge B")], lines_from_kml(path))
    assert "Ridge B" in text and notes == ["kept 'Ridge B' (not in the file; delete it in the "
                                           "crossings file)"]  # fmt: skip


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("not xml", "not a readable KML"),
        (
            '<?xml version="1.0"?><!DOCTYPE k [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]><k>&b;</k>',
            "not a readable KML",
        ),
        ('<kml xmlns="http://www.opengis.net/kml/2.2"><Document/></kml>', "contains no lines"),
        (
            '<kml xmlns="http://www.opengis.net/kml/2.2"><Placemark><name>X</name><LineString>'
            "<coordinates>12.9,42.3,0</coordinates></LineString></Placemark></kml>",
            "two points",
        ),
    ],
)
def test_bad_kml_is_refused_and_the_crossings_stay(
    tmp_path: Path, content: str, message: str
) -> None:
    from comp_prep.cards.kml import lines_from_kml
    from comp_prep.cards.sections import SectionsError

    path = tmp_path / "bad.kml"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(SectionsError, match=message):
        lines_from_kml(path)


def test_lines_from_google_earth_update_the_crossings_file_before_the_cards(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from comp_prep.cards.kml import write_kml
    from comp_prep.cards.run import import_lines

    sections_file = project / "sections.csv"
    sections_file.write_text(SECTIONS_HEADER + "Near home,42.40,12.80,42.45,12.80,3,x\n",
                             encoding="utf-8")  # fmt: skip
    kml = project / "edited.kml"
    write_kml([Section(2, "Near home", 42.40, 12.80, 42.47, 12.82, 3.0, "x")], kml)

    assert import_lines(kml, sections_file) == 0

    assert "42.470000,12.820000" in sections_file.read_text("utf-8")
    assert "moved 'Near home'" in capsys.readouterr().out


def test_cards_run_writes_the_google_earth_file_and_the_diagnosis(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run_cards(project, "Near home,42.40,12.80,42.45,12.80,3,\n")
    assert "<name>Near home</name>" in (project / "data/cards/crossings.kml").read_text("utf-8")
    assert "0 of 0 came into the corridor, 0 crossed it the other way" in capsys.readouterr().out


KML_HEAD = '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'


def _kml_line(name: str, a: tuple[float, float], b: tuple[float, float]) -> str:
    return (f"<Placemark><name>{name}</name><LineString><coordinates>{a[1]},{a[0]},0 "
            f"{b[1]},{b[0]},0</coordinates></LineString></Placemark>")  # fmt: skip


@pytest.mark.parametrize(
    "kml",
    [
        "not xml at all",
        KML_HEAD + _kml_line("Near home", (42.40, 12.80), (42.401, 12.80)) + "</Document></kml>",
        KML_HEAD + _kml_line("Near home", (42.40, 12.80), (52.40, 12.80)) + "</Document></kml>",
    ],
    ids=["broken file", "line under 1 km", "far from Rieti"],
)
def test_bad_lines_leave_the_crossings_file_exactly_as_it_was(
    tmp_path: Path, kml: str, capsys: pytest.CaptureFixture[str]
) -> None:
    from comp_prep.cards.run import import_lines

    sections_file = tmp_path / "sections.csv"
    sections_file.write_text(SECTIONS_HEADER + "Near home,42.40,12.80,42.45,12.80,3,x\n",
                             encoding="utf-8")  # fmt: skip
    before = sections_file.read_bytes()
    path = tmp_path / "edited.kml"
    path.write_text(kml, encoding="utf-8")

    assert import_lines(path, sections_file) == 2

    assert sections_file.read_bytes() == before
    assert "The crossings file is unchanged" in capsys.readouterr().out


def test_lines_from_option_moves_the_crossings_and_makes_the_cards(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project)  # the command works with data/, landables/ and sections/ here
    sections_dir = project / "sections"
    sections_dir.mkdir()
    (sections_dir / "sections.csv").write_text(
        SECTIONS_HEADER + "Near home,42.40,12.80,42.45,12.80,3,x\n", encoding="utf-8"
    )
    (sections_dir / "assumptions.toml").write_bytes(
        (ROOT / "sections" / "assumptions.toml").read_bytes()
    )
    kml = project / "edited.kml"
    kml.write_text(KML_HEAD + _kml_line("Near home", (42.40, 12.80), (42.47, 12.82))
                   + "</Document></kml>", encoding="utf-8")  # fmt: skip

    main(["cards", "--lines-from", str(kml)])

    assert "42.470000,12.820000" in (sections_dir / "sections.csv").read_text("utf-8")
    assert "12.820000,42.470000" in (project / "data/cards/crossings.kml").read_text("utf-8")


def test_failed_lines_from_import_stops_before_any_card_is_written(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(project)
    (project / "sections").mkdir()
    (project / "sections" / "sections.csv").write_text(
        SECTIONS_HEADER + "Near home,42.40,12.80,42.45,12.80,3,x\n", encoding="utf-8"
    )
    (project / "sections" / "assumptions.toml").write_bytes(
        (ROOT / "sections" / "assumptions.toml").read_bytes()
    )  # so that a run ignoring the failed import would really write cards
    kml = project / "bad.kml"
    kml.write_text("not xml", encoding="utf-8")

    assert main(["cards", "--lines-from", str(kml)]) == 2
    assert not (project / "data" / "cards").exists()


def test_the_card_shows_the_diagnosis_numbers(tmp_path: Path) -> None:
    from comp_prep.cards.report import write_html

    observed = Observed([], 0, 0, None, None, True, {}, flights_read=3, near_flights=2,
                        reverse_crossings=1)  # fmt: skip
    card = make_card(_result(_field("F"), 1500.0), observed, [], _settings())
    write_html([card], _settings(), "wind", tmp_path / "c.html")
    page = (tmp_path / "c.html").read_text("utf-8")
    assert "of 3 15 m logs read, 2 came into the corridor and 1 crossed it the other way" in page
