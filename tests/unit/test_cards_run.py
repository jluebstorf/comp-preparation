"""Spec 004 AC4-AC5: card warnings and the `comp-prep cards` command, end to end. Synthetic."""

from __future__ import annotations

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
    write_csv([card], tmp_path / "c.csv")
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

    assert code == 0
    out = capsys.readouterr().out
    assert "Near home: minimum safe" in out and "headwind: no wind data yet" in out
    page = (project / "data/cards/cards.html").read_text("utf-8")
    assert "GPS height above sea level, as on your LX9070" in page
    assert "150 m above the terrain" in page and "Copernicus" in page
    rows = (project / "data/cards/cards.csv").read_text("utf-8-sig").splitlines()
    near = rows[1].split(",")
    assert near[0] == "Near home" and near[8] == "HOME" and near[4] == "no data"
    assert int(near[2]) % 10 == 0 and int(near[2]) > 400 + 300 + 30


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
