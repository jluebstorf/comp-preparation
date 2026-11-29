"""Guardrail: flight logs and derived pilot data never enter git.

Enforces the brief (§5, §6) as amended by ADR-0007: saved SoaringSpot pages and the competitions'
Downloads files may be tracked in this private repository; IGC flight logs (and other track
formats), the catalogue database and everything else under data/ stay local and are never
committed. Changing this test requires an ADR.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_SUFFIXES = {".igc", ".nmea", ".kml", ".kmz", ".duckdb", ".parquet", ".sqlite", ".db"}
# ADR-0007: the only tracked paths under data/.
ALLOWED_DATA = (
    re.compile(r"^data/inbox/[^/]+/pages/[^/]+\.html?$", re.IGNORECASE),
    re.compile(r"^data/inbox/[^/]+/downloads/[^/]+$"),
)


def _tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, text=True
    )
    return [name for name in result.stdout.split("\0") if name]


def _allowed(name: str) -> bool:
    if Path(name).suffix.lower() in FORBIDDEN_SUFFIXES:
        return False
    if name.startswith("data/"):
        return any(pattern.match(name) for pattern in ALLOWED_DATA)
    return True


def test_no_flight_data_files_are_tracked() -> None:
    offending = [name for name in _tracked_files() if not _allowed(name)]
    assert offending == [], f"Flight/pilot data must stay out of git: {offending}"


def _ignored(path: str) -> bool:
    result = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT, check=False)
    return result.returncode == 0


def test_data_folder_is_git_ignored_except_saved_pages() -> None:
    assert _ignored("data/raw/example.igc")
    assert _ignored("data/catalogue/catalogue.duckdb")
    assert _ignored("data/catalogue/missing.html")
    assert _ignored("data/inbox/cim-2026/igc/68F_LEO.igc")
    assert _ignored("data/inbox/cim-2026/notes.txt")
    assert not _ignored("data/inbox/cim-2026/pages/results.html")
    assert not _ignored("data/inbox/cim-2026/downloads/Rieti26_TP.cup")


def test_igc_files_are_git_ignored_anywhere() -> None:
    assert _ignored("some/other/place/FLIGHT.IGC")
    assert _ignored("data/inbox/cim-2026/pages/68F_LEO.igc")


def test_allowed_paths_are_exactly_pages_and_downloads() -> None:
    assert _allowed("data/inbox/cim-2026/pages/results.html")
    assert _allowed("data/inbox/cim-2026/downloads/Rieti26_TP.cup")
    assert not _allowed("data/inbox/cim-2026/igc/68F_LEO.igc")
    assert not _allowed("data/inbox/cim-2026/downloads/track.kml")
    assert not _allowed("data/inbox/cim-2026/pages/notes.txt")
    assert not _allowed("data/catalogue/catalogue.duckdb")
    assert not _allowed("data/catalogue/missing.html")
