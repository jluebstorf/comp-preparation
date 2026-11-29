"""Guardrail: flight logs and pilot data never enter git.

Enforces the brief (§5, §6): IGC files and results contain other pilots' names; they stay local
for personal analysis and are never committed. Changing this test requires an ADR.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_SUFFIXES = {".igc", ".nmea", ".kml", ".kmz", ".duckdb", ".parquet", ".sqlite", ".db"}
FORBIDDEN_DIRS = ("data/",)


def _tracked_files() -> list[str]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True, text=True
    )
    return [name for name in result.stdout.split("\0") if name]


def test_no_flight_data_files_are_tracked() -> None:
    offending = [
        name
        for name in _tracked_files()
        if Path(name).suffix.lower() in FORBIDDEN_SUFFIXES
        or any(name.startswith(prefix) for prefix in FORBIDDEN_DIRS)
    ]
    assert offending == [], f"Flight/pilot data must stay out of git: {offending}"


def test_data_folder_is_git_ignored() -> None:
    result = subprocess.run(
        ["git", "check-ignore", "-q", "data/raw/example.igc"], cwd=ROOT, check=False
    )
    assert result.returncode == 0, "data/ must be listed in .gitignore"


def test_igc_files_are_git_ignored_anywhere() -> None:
    result = subprocess.run(
        ["git", "check-ignore", "-q", "some/other/place/FLIGHT.IGC"], cwd=ROOT, check=False
    )
    assert result.returncode == 0, "*.igc / *.IGC must be listed in .gitignore"
