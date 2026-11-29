"""Guardrail: landable fields reach safety calculations only through one function.

Spec 003 AC6 and the brief's worst outcome ("listing a field that is not landable"): only fields
the PO marked ``checked = yes`` without a blocking finding may be used for safety heights. That
filter lives in ``comp_prep.geo.safety.landables_for_safety``. This test proves that no other code
reads the waypoint table of the geo database or the PO's checked list directly. Changing this test
requires an ADR (ADR-0008).
"""

from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "comp_prep"

# Who may touch what.
WAYPOINT_TABLE = re.compile(r"\b(?:FROM|JOIN)\s+waypoints\b", re.IGNORECASE)
CHECKED_LIST = re.compile(r"\b(?:read_checked_list|parse_checked_list)\b")
ALLOWED_TABLE_READERS = {"geo/safety.py"}
ALLOWED_LIST_READERS = {"geo/checked_list.py", "geo/run.py"}


def _offenders(pattern: re.Pattern[str], allowed: set[str]) -> list[str]:
    found = []
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        if relative not in allowed and pattern.search(path.read_text(encoding="utf-8")):
            found.append(relative)
    return found


def test_only_the_safety_function_reads_the_waypoint_table() -> None:
    assert _offenders(WAYPOINT_TABLE, ALLOWED_TABLE_READERS) == [], (
        "Use comp_prep.geo.safety.landables_for_safety for landable fields"
    )


def test_only_the_geo_command_reads_the_checked_list() -> None:
    assert _offenders(CHECKED_LIST, ALLOWED_LIST_READERS) == [], (
        "Use comp_prep.geo.safety.landables_for_safety for landable fields"
    )


def test_the_patterns_catch_a_direct_read() -> None:
    assert WAYPOINT_TABLE.search('con.execute("SELECT name FROM waypoints WHERE landable")')
    assert WAYPOINT_TABLE.search("select * from x join waypoints using (line)")
    assert CHECKED_LIST.search("entries = read_checked_list(path)")


def test_the_safety_function_exists_where_the_guardrail_expects_it() -> None:
    source = (SRC / "geo" / "safety.py").read_text(encoding="utf-8")
    assert "def landables_for_safety(" in source
    assert "checked = 'yes'" in source
