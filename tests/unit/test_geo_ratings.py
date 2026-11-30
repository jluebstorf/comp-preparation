"""Spec 003 AC9-AC11 (ADR-0010): streckenflug.at ratings for landable fields. Synthetic data."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from geo_fixtures import FIELD, HOME, OPENAIR, TP, FakeHost, cup, tile_bytes

from comp_prep.geo.checks import (
    DUPLICATE,
    OLD_RATING,
    POSSIBLE_MATCH,
    RATING_UNCONFIRMED,
    check_points,
)
from comp_prep.geo.cup import CupError, CupFile, parse_cup, read_cup
from comp_prep.geo.ratings import attach, read_ratings
from comp_prep.geo.run import GeoInputError, find_ratings, run_geo
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable, landables_for_safety
from comp_prep.geo.terrain import Terrain

RATING_HEADER = "name,code,country,lat,lon,elev,style,rwdir,rwlen,rwwidth,freq,desc,userdata,pics\n"


def _catalogue_line(
    name: str, lat: str, elev: str = "400m", style: int = 3, desc: str = "Wiese"
) -> str:
    code = "".join(ch for ch in name if ch.isalnum())[:8].upper() + lat[:4]
    return f'"{name}",{code},IT,{lat},01230.000E,{elev},{style},090,400m,50m,,"{desc}",,"1.jpg"'


def _catalogue(*lines: str) -> str:
    return RATING_HEADER + "\n".join(lines) + "\n"


# FIELD (organisers) is at 42°30.000' N, 12°30.000' E, stated 700 m; the terrain there is 400 m.
# One minute of latitude is 1852 m: 0.100' = 185 m, 0.300' = 556 m, 1.000' = 1852 m.
NEAR = "4230.100N"  # 185 m from FIELD: an automatic match
MAYBE = "4230.300N"  # 556 m: a field of its own, "possible match"
AWAY = "4231.000N"  # 1852 m: a field of its own, no flag


def _cupx(points: str, *, prepend_pictures: bool = True) -> bytes:
    """A .cupx as SeeYou writes it: a pictures zip followed by a zip with POINTS.CUP."""
    pictures, points_zip = io.BytesIO(), io.BytesIO()
    with zipfile.ZipFile(pictures, "w") as archive:
        archive.writestr("pics/1.jpg", b"\xff\xd8 not really a picture")
    with zipfile.ZipFile(points_zip, "w") as archive:
        archive.writestr("POINTS.CUP", points)
    return (pictures.getvalue() if prepend_pictures else b"") + points_zip.getvalue()


@pytest.fixture
def inbox(tmp_path: Path) -> Path:
    downloads = tmp_path / "data" / "inbox" / "cim-2026" / "downloads"
    downloads.mkdir(parents=True)
    (downloads / "TP.cup").write_text(cup(HOME, FIELD, TP), encoding="utf-8")
    (downloads / "AS.txt").write_text(OPENAIR, encoding="utf-8")
    return tmp_path / "data" / "inbox"


def _write_catalogue(inbox: Path, *lines: str, folder: str = "streckenflug-20261130") -> Path:
    path = inbox / folder / "region.cupx"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(_cupx(_catalogue(*lines)))
    return path


def _run(tmp_path: Path, inbox: Path) -> int:
    return run_geo(
        inbox=inbox,
        out=tmp_path / "data" / "geo",
        checked_path=tmp_path / "landables" / "checked.csv",
        cup=None,
        airspace=None,
        offline=False,
        terrain_dir=tmp_path / "data" / "terrain",
        fetch=FakeHost({(42, 12): tile_bytes(42, 12)}),
    )


def _safe(tmp_path: Path) -> dict[str, SafeLandable]:
    db, checked = tmp_path / "data/geo/geo.duckdb", tmp_path / "landables" / "checked.csv"
    return {s.name: s for s in landables_for_safety(db, checked)}


def _mark(tmp_path: Path, name: str, value: str) -> None:
    path = tmp_path / "landables" / "checked.csv"
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    lines = [ln.replace(",no,", f",{value},", 1) if ln.startswith(name + ",") else ln
             for ln in lines]  # fmt: skip
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# --- AC9: reading the catalogue ------------------------------------------------------------


def test_catalogue_name_gives_category_year_and_clean_name() -> None:
    fields = parse_cup(_catalogue(_catalogue_line("Alanno (Kat A 2021)", NEAR))).waypoints

    rated = read_ratings(CupFile(fields, []))

    assert rated.problems == []
    (rating,) = rated.ratings
    assert (rating.category, rating.year, rating.colour) == ("A", 2021, "green")
    assert rating.field.name == "Alanno" and rating.field.source == "streckenflug.at"


def test_catalogue_name_without_category_or_landable_type_is_reported_with_its_line() -> None:
    fields = parse_cup(
        _catalogue(
            _catalogue_line("Somewhere", NEAR),
            _catalogue_line("Hill (Kat A 2021)", AWAY, style=1),
            _catalogue_line("Odd (Kat D 2021)", MAYBE),
        )
    ).waypoints

    rated = read_ratings(CupFile(fields, []))

    assert rated.ratings == []
    assert [line for line, _ in rated.problems] == [2, 3, 4]
    assert "no category" in rated.problems[0][1] and "not a landable" in rated.problems[1][1]


def test_cupx_is_read_through_its_points_file(tmp_path: Path) -> None:
    path = tmp_path / "region.cupx"
    path.write_bytes(_cupx(_catalogue(_catalogue_line("Alanno (Kat A 2021)", NEAR))))

    assert [w.name for w in read_cup(path).waypoints] == ["Alanno (Kat A 2021)"]


def test_cupx_without_points_file_or_not_a_zip_is_an_error(tmp_path: Path) -> None:
    empty = tmp_path / "empty.cupx"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("pics/1.jpg", b"x")
    empty.write_bytes(buffer.getvalue())
    broken = tmp_path / "broken.cupx"
    broken.write_bytes(b"not a zip")

    with pytest.raises(CupError, match=r"has no POINTS\.CUP inside"):
        read_cup(empty)
    with pytest.raises(CupError, match="is damaged"):
        read_cup(broken)


def test_run_without_a_catalogue_works_as_before_and_says_so(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(tmp_path, inbox) == 0

    out = capsys.readouterr().out
    assert "No streckenflug.at catalogue found" in out
    assert "Usable for safety heights: 0" in out
    assert _safe(tmp_path) == {}


def test_newest_catalogue_folder_is_used_and_two_catalogues_are_refused(inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Old (Kat A 2021)", NEAR), folder="streckenflug-2025")
    newest = _write_catalogue(inbox, _catalogue_line("New (Kat A 2021)", NEAR))
    assert find_ratings(inbox) == newest

    (newest.parent / "other.cupx").write_bytes(newest.read_bytes())
    with pytest.raises(GeoInputError, match="several catalogues"):
        find_ratings(inbox)


def test_catalogue_folder_without_a_catalogue_file_is_an_error(inbox: Path) -> None:
    (inbox / "streckenflug-20261130").mkdir()
    with pytest.raises(GeoInputError, match=r"no streckenflug\.at catalogue"):
        find_ratings(inbox)


# --- AC10: matching ------------------------------------------------------------------------


def test_organisers_field_takes_the_nearest_rating_within_300_m() -> None:
    organisers = parse_cup(cup(HOME, FIELD, TP)).waypoints
    ratings = read_ratings(
        parse_cup(
            _catalogue(
                _catalogue_line("Far (Kat B 2021)", "4230.150N"),  # 278 m
                _catalogue_line("Near (Kat A 2021)", NEAR),  # 185 m
            )
        )
    ).ratings

    matched = attach(organisers, ratings)

    assert matched.rating[1].field.name == "Near"  # FIELD
    # The farther one describes the same field: it is not added again, FIELD carries a note.
    assert [w.name for w in matched.waypoints] == ["HOME", "FIELD", "001TP"]
    assert "'Far'" in matched.possible_match[1] and "is not used" in matched.possible_match[1]


def test_catalogue_field_beyond_300_m_is_added_and_within_1_km_flagged(
    tmp_path: Path, inbox: Path
) -> None:
    _write_catalogue(
        inbox,
        _catalogue_line("Maybe (Kat A 2021)", MAYBE),
        _catalogue_line("Away (Kat A 2021)", AWAY),
    )
    _run(tmp_path, inbox)

    safe = _safe(tmp_path)
    assert set(safe) == {"Maybe", "Away"}  # FIELD itself has no rating and is not checked
    assert any(w.startswith(POSSIBLE_MATCH) for w in safe["Maybe"].warnings)
    assert not any(w.startswith(POSSIBLE_MATCH) for w in safe["Away"].warnings)
    assert safe["Away"].source == "streckenflug.at"


def test_same_name_in_both_sources_is_not_a_duplicate_but_twice_in_the_catalogue_is() -> None:
    organisers = parse_cup(cup(FIELD)).waypoints
    ratings = read_ratings(
        parse_cup(
            _catalogue(
                _catalogue_line("FIELD (Kat A 2021)", AWAY),
                _catalogue_line("Twin (Kat A 2021)", "4235.000N"),
                _catalogue_line("Twin (Kat A 2019)", "4237.000N"),
            )
        )
    ).ratings
    matched = attach(organisers, ratings)
    points = check_points(matched.waypoints, Terrain(Path("/nonexistent")))

    kinds = {p.waypoint.name + "/" + p.waypoint.source: p.kinds for p in points}
    assert DUPLICATE not in kinds["FIELD/organisers"]
    assert DUPLICATE not in kinds["FIELD/streckenflug.at"]
    assert DUPLICATE in kinds["Twin/streckenflug.at"]


# --- AC11: rated fields for safety ---------------------------------------------------------


def test_rated_field_confirmed_by_terrain_is_used_with_terrain_height_and_basis(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # FIELD's organisers' height (700 m) is wrong; catalogue (405 m) and terrain (400 m) agree.
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR, elev="405m"))

    _run(tmp_path, inbox)

    field = _safe(tmp_path)["FIELD"]
    assert field.field_elevation_m == pytest.approx(400.0)
    assert field.colour == "green" and not field.emergency_only
    assert field.basis == "rated by streckenflug.at 2021 (Kat A), not checked by you"
    assert field.rating_note == ""
    out = capsys.readouterr().out
    assert "Kat A (green) 1, Kat B (yellow) 0, Kat C (red) 0; 1 matched" in out
    assert "Usable for safety heights: 1 (rated green 1)" in out


def test_rating_whose_height_disagrees_with_terrain_is_not_used(
    tmp_path: Path, inbox: Path
) -> None:
    _write_catalogue(
        inbox,
        _catalogue_line("Campo (Kat A 2021)", NEAR, elev="460m"),  # +60 m
        _catalogue_line("Nowhere (Kat A 2021)", AWAY, elev=""),  # no elevation
    )

    _run(tmp_path, inbox)

    assert _safe(tmp_path) == {}
    rows = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig")
    assert rows.count(RATING_UNCONFIRMED) >= 2


def test_rating_within_50_m_of_terrain_is_confirmed(tmp_path: Path, inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR, elev="450m"))
    _run(tmp_path, inbox)
    assert set(_safe(tmp_path)) == {"FIELD"}


def test_old_rating_is_used_with_a_warning_and_its_year(tmp_path: Path, inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2008)", NEAR))

    _run(tmp_path, inbox)

    field = _safe(tmp_path)["FIELD"]
    assert "2008" in field.basis
    assert any(w.startswith(OLD_RATING) and "2008" in w for w in field.warnings)


def test_rating_from_2015_is_not_old(tmp_path: Path, inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2015)", NEAR))
    _run(tmp_path, inbox)
    assert not any(w.startswith(OLD_RATING) for w in _safe(tmp_path)["FIELD"].warnings)


def test_kat_b_is_yellow_with_its_caution_and_kat_c_is_red_emergency_only(
    tmp_path: Path, inbox: Path
) -> None:
    _write_catalogue(
        inbox,
        _catalogue_line("Campo (Kat B 2021)", NEAR, desc="Vorsicht! Feld, Breite 50m"),
        _catalogue_line("Last (Kat C 2021)", AWAY, desc="Nur Notfall"),
    )

    _run(tmp_path, inbox)

    safe = _safe(tmp_path)
    assert (safe["FIELD"].colour, safe["FIELD"].emergency_only) == ("yellow", False)
    assert safe["FIELD"].rating_note == "Vorsicht! Feld, Breite 50m"
    assert (safe["Last"].colour, safe["Last"].emergency_only) == ("red", True)
    assert safe["Last"].rating_note == "Nur Notfall"


def test_po_unusable_vetoes_a_rated_field(tmp_path: Path, inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR))
    _run(tmp_path, inbox)
    assert "FIELD" in _safe(tmp_path)

    _mark(tmp_path, "FIELD", "unusable")
    _run(tmp_path, inbox)

    assert "FIELD" not in _safe(tmp_path)
    assert ",unusable," in (tmp_path / "landables" / "checked.csv").read_text("utf-8-sig")


def test_po_check_comes_first_even_when_the_rating_is_not_confirmed(
    tmp_path: Path, inbox: Path
) -> None:
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR, elev="900m"))
    _run(tmp_path, inbox)
    _mark(tmp_path, "FIELD", "yes")
    _run(tmp_path, inbox)

    field = _safe(tmp_path)["FIELD"]
    assert field.basis == CHECKED_BY_PO
    assert field.colour == "green"  # the rating is still shown


def test_rating_does_not_release_a_duplicate_pair(tmp_path: Path, inbox: Path) -> None:
    twin = '"FIELD TWIN",FT,,4230.050N,01230.000E,700.0m,3,90,300.0m,,'  # 93 m from FIELD
    (inbox / "cim-2026" / "downloads" / "TP.cup").write_text(
        cup(HOME, FIELD, twin, TP), encoding="utf-8"
    )
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR))

    _run(tmp_path, inbox)

    assert _safe(tmp_path) == {}  # ADR-0009: only the PO's check of one entry resolves it


def test_catalogue_fields_are_not_written_into_the_checked_list(
    tmp_path: Path, inbox: Path
) -> None:
    _write_catalogue(inbox, _catalogue_line("Away (Kat A 2021)", AWAY))
    _run(tmp_path, inbox)
    text = (tmp_path / "landables" / "checked.csv").read_text("utf-8-sig")
    assert "Away" not in text  # private-use terms; the PO's manual pass comes later (B-034)


def test_suspicious_list_shows_rating_and_source_and_the_terms(tmp_path: Path, inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Maybe (Kat B 2008)", MAYBE))
    _run(tmp_path, inbox)

    rows = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig").splitlines()
    maybe = next(r for r in rows if ",Maybe," in r)
    assert "Kat B 2008 (yellow)" in maybe and "streckenflug.at" in maybe
    page = (tmp_path / "data/geo/suspicious-fields.html").read_text("utf-8")
    assert "private use only" in page


def test_unreadable_catalogue_line_makes_the_run_report_a_problem(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_catalogue(inbox, _catalogue_line("No category", AWAY))

    assert _run(tmp_path, inbox) == 1
    assert "1 catalogue line(s) could not be used" in capsys.readouterr().out


# --- Review round 1 ------------------------------------------------------------------------


def test_one_rating_goes_to_one_organisers_field_only(tmp_path: Path, inbox: Path) -> None:
    # Two organisers' fields 463 m apart (not duplicates); one catalogue field 185 m from FIELD
    # and 278 m from NORTH. Only the nearer field may take the club's rating.
    north = '"NORTH",NORTH,,4230.250N,01230.000E,400.0m,3,90,300.0m,,'
    (inbox / "cim-2026" / "downloads" / "TP.cup").write_text(
        cup(HOME, FIELD, north, TP), encoding="utf-8"
    )
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR))

    _run(tmp_path, inbox)

    assert set(_safe(tmp_path)) == {"FIELD"}
    rows = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig").splitlines()
    north_row = next(r for r in rows if ",NORTH," in r)
    assert POSSIBLE_MATCH in north_row and "has no rating" in north_row


def test_unreadable_catalogue_line_is_reported_with_its_line_number(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = _catalogue_line("Broken (Kat A 2021)", "4299.000N")  # minutes >= 60
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", NEAR), bad)

    assert _run(tmp_path, inbox) == 1

    out = capsys.readouterr().out
    assert "1 catalogue line(s) could not be used" in out and "line 3:" in out
    assert set(_safe(tmp_path)) == {"FIELD"}


@pytest.mark.parametrize(
    ("make", "message"),
    [
        ("encrypted", "cannot be opened"),
        ("two", "has 2 POINTS.CUP"),
        ("damaged", "is damaged"),
    ],
)
def test_damaged_or_encrypted_cupx_gives_a_clear_error(
    tmp_path: Path, make: str, message: str
) -> None:
    path = tmp_path / "x.cupx"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("POINTS.CUP", _catalogue(_catalogue_line("A (Kat A 2021)", NEAR)) * 50)
    data = bytearray(buffer.getvalue())
    if make == "two":
        two = io.BytesIO()
        with zipfile.ZipFile(two, "w") as archive:
            archive.writestr("POINTS.CUP", "a")
            archive.writestr("points.cup", "b")
        data = bytearray(two.getvalue())
    elif make == "encrypted":
        data[6] |= 0x01  # local header: "encrypted" flag
        central = data.rfind(b"PK\x01\x02")
        data[central + 8] |= 0x01  # central directory: "encrypted" flag
    else:
        start = 30 + len("POINTS.CUP")
        data[start + 5 : start + 25] = b"\x00" * 20  # garble the compressed data
    path.write_bytes(bytes(data))

    with pytest.raises(CupError, match=message):
        read_cup(path)


def test_failure_to_count_usable_fields_is_unknown_not_zero(
    tmp_path: Path, inbox: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import comp_prep.geo.run as run_module
    from comp_prep.geo.safety import StaleDatabaseError

    def stale(*_: object) -> list[SafeLandable]:
        raise StaleDatabaseError("checked list changed")

    monkeypatch.setattr(run_module, "landables_for_safety", stale)

    assert _run(tmp_path, inbox) == 1
    out = capsys.readouterr().out
    assert "Usable for safety heights: UNKNOWN" in out and "Usable for safety heights: 0" not in out


def test_second_catalogue_entry_near_a_rated_field_is_not_added_again(
    tmp_path: Path, inbox: Path
) -> None:
    _write_catalogue(
        inbox,
        _catalogue_line("Campo (Kat A 2021)", "4230.090N"),  # 167 m
        _catalogue_line("Campo bis (Kat A 2021)", NEAR),  # 185 m: would be a duplicate of FIELD
        _catalogue_line("Campo ter (Kat A 2021)", "4230.130N"),  # 241 m: would count it twice
    )
    _run(tmp_path, inbox)
    _mark(tmp_path, "FIELD", "yes")
    _run(tmp_path, inbox)

    safe = _safe(tmp_path)
    assert set(safe) == {"FIELD"} and safe["FIELD"].basis == CHECKED_BY_PO
    notes = "; ".join(safe["FIELD"].warnings)
    assert "'Campo bis'" in notes and "'Campo ter'" in notes and "is not used" in notes


@pytest.mark.parametrize(("lat", "matched"), [("4230.157N", True), ("4230.167N", False)])
def test_match_limit_is_300_m(tmp_path: Path, inbox: Path, lat: str, matched: bool) -> None:
    # 0.157' = 291 m, 0.167' = 309 m from FIELD
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", lat))
    _run(tmp_path, inbox)
    assert set(_safe(tmp_path)) == ({"FIELD"} if matched else {"Campo"})


@pytest.mark.parametrize(("lat", "flagged"), [("4230.534N", True), ("4230.545N", False)])
def test_possible_match_limit_is_1_km(tmp_path: Path, inbox: Path, lat: str, flagged: bool) -> None:
    # 0.534' = 990 m, 0.545' = 1010 m from FIELD
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2021)", lat))
    _run(tmp_path, inbox)
    warnings = _safe(tmp_path)["Campo"].warnings
    assert any(w.startswith(POSSIBLE_MATCH) for w in warnings) is flagged


def test_rating_from_2014_is_old(tmp_path: Path, inbox: Path) -> None:
    _write_catalogue(inbox, _catalogue_line("Campo (Kat A 2014)", NEAR))
    _run(tmp_path, inbox)
    assert any(w.startswith(OLD_RATING) for w in _safe(tmp_path)["FIELD"].warnings)


def test_catalogue_field_never_inherits_the_po_check_of_a_same_named_field(
    tmp_path: Path, inbox: Path
) -> None:
    # Same name and code as the organisers' FIELD, far away, and its elevation is not confirmed.
    same = f'"FIELD (Kat A 2021)",FIELD,IT,{AWAY},01230.000E,900m,3,090,400m,50m,,"Wiese",,""'
    _write_catalogue(inbox, same)
    _run(tmp_path, inbox)
    _mark(tmp_path, "FIELD", "yes")
    _run(tmp_path, inbox)

    db, checked = tmp_path / "data/geo/geo.duckdb", tmp_path / "landables" / "checked.csv"
    safe = landables_for_safety(db, checked)
    assert [(s.name, s.source) for s in safe] == [("FIELD", "organisers")]
    rows = (tmp_path / "data/geo/suspicious-fields.csv").read_text("utf-8-sig").splitlines()
    catalogue_row = next(r for r in rows if "streckenflug.at" in r and ",FIELD," in r)
    assert ",yes," not in catalogue_row
