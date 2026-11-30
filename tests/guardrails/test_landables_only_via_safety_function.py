"""Guardrail: landable fields reach safety calculations only through one function.

Spec 003 AC6 and the brief's worst outcome ("listing a field that is not landable"): only fields
the PO marked ``checked = yes`` without a blocking finding may be used for safety heights. That
filter lives in ``comp_prep.geo.safety.landables_for_safety``. This test proves that no other code
reads the landable fields another way:

- the ``waypoints`` table of the geo database (any spelling: quoted, schema prefix, ``.table()``);
- the organisers' waypoint file (``read_cup`` / ``parse_cup``), the ``landable`` flag or
  ``LANDABLE_STYLES`` outside the ``geo`` package (B-006/B-007 will need turnpoints from the .cup:
  add a turnpoint-only function in ``geo`` for that, never filter landables yourself);
- the PO's checked list (``read_checked_list`` / ``parse_checked_list`` or the file name).

ADR-0012 allows one narrow second reader, ``airfields_for_flight_ends`` (airfield positions only,
to tell where a past flight ended); it may be used only by the danger-map files listed below.

Changing this test requires an ADR (ADR-0008, ADR-0012).
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "comp_prep"

WAYPOINT_TABLE = re.compile(
    r"\b(?:FROM|JOIN)\s+(?:[\"`]?\w+[\"`]?\.)?[\"`]?waypoints\b|\.table\(\s*[\"']waypoints",
    re.IGNORECASE,
)
CUP_READER = re.compile(r"\b(?:read_cup|parse_cup)\b")
LANDABLE_FLAG = re.compile(r"\.landable\b|\bLANDABLE_STYLES\b")
CHECKED_LIST_READER = re.compile(r"\b(?:read_checked_list|parse_checked_list)\b")
# The file name as a path in code ("checked.csv" or ".../checked.csv"), not in prose or HTML.
CHECKED_LIST_FILE = re.compile(r"[\"'/]checked\.csv[\"']")
# ADR-0012: unchecked airfield positions, never for safety heights.
FLIGHT_END_AIRFIELDS = re.compile(
    r"\b(?:airfields_for_flight_ends|AirfieldPosition|nearest_airfield)\b"
)

RULES: list[tuple[re.Pattern[str], set[str] | str, str]] = [
    # (pattern, files allowed to contain it, what to use instead)
    (WAYPOINT_TABLE, {"geo/safety.py"}, "landables_for_safety"),
    (CUP_READER, {"geo/cup.py", "geo/run.py"}, "landables_for_safety"),
    (LANDABLE_FLAG, "geo/", "landables_for_safety"),
    (CHECKED_LIST_READER, {"geo/checked_list.py", "geo/run.py"}, "landables_for_safety"),
    (CHECKED_LIST_FILE, {"cli.py"}, "the --checked option of comp-prep geo"),
    (
        FLIGHT_END_AIRFIELDS,
        {"geo/safety.py", "routes/flight.py", "routes/maps.py", "routes/run.py"},
        "landables_for_safety (ADR-0012: airfield positions are for past flight ends only)",
    ),
]


def _allowed(relative: str, allowed: set[str] | str) -> bool:
    return relative.startswith(allowed) if isinstance(allowed, str) else relative in allowed


def _offenders(pattern: re.Pattern[str], allowed: set[str] | str) -> list[str]:
    found = []
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if not _allowed(relative, allowed) and pattern.search(path.read_text(encoding="utf-8")):
            found.append(relative)
    return found


def test_landable_fields_are_read_only_through_the_safety_function() -> None:
    for pattern, allowed, instead in RULES:
        offenders = _offenders(pattern, allowed)
        assert offenders == [], f"{offenders} match {pattern.pattern!r}: use {instead}"


def test_the_patterns_catch_a_direct_read() -> None:
    for text in (
        'con.execute("SELECT name FROM waypoints WHERE landable")',
        "select * from x join waypoints using (line)",
        'SELECT * FROM "waypoints"',
        "SELECT * FROM main.waypoints",
        'SELECT * FROM "main"."waypoints"',
        'con.table("waypoints")',
    ):
        assert WAYPOINT_TABLE.search(text), text
    assert not WAYPOINT_TABLE.search("CREATE TABLE waypoints (line INTEGER)")
    assert CUP_READER.search("points = read_cup(path).waypoints")
    assert LANDABLE_FLAG.search("[w for w in points if w.landable]")
    assert LANDABLE_FLAG.search("if wp.style in LANDABLE_STYLES:")
    assert CHECKED_LIST_READER.search("entries = read_checked_list(path)")
    assert CHECKED_LIST_FILE.search('csv.reader(open("landables/checked.csv"))')
    assert CHECKED_LIST_FILE.search('Path("landables") / "checked.csv"')
    assert not CHECKED_LIST_FILE.search("in ``landables/checked.csv``, it has")
    assert FLIGHT_END_AIRFIELDS.search("from comp_prep.geo.safety import AirfieldPosition")
    assert FLIGHT_END_AIRFIELDS.search("fields = airfields_for_flight_ends(db)")
    assert FLIGHT_END_AIRFIELDS.search("d, f = nearest_airfield(lat, lon, fields)")


def test_the_safety_function_exists_where_the_guardrail_expects_it() -> None:
    source = (SRC / "geo" / "safety.py").read_text(encoding="utf-8")
    assert "def landables_for_safety(" in source
    assert "checked = 'yes'" in source
