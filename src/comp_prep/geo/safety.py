"""The only way to get landable fields for a safety calculation (spec 003, AC6).

A field is returned only if the PO marked it ``checked = yes`` in ``landables/checked.csv``, it has
no blocking finding (impossible position, duplicate, unknown terrain height) and its terrain
height is known. If the checked list was edited after the last ``comp-prep geo`` run, this
refuses to answer until the command has been run again, so a field the PO has just un-checked is
never used from an older database.

Guardrail: ``tests/guardrails/test_landables_only_via_safety_function.py`` proves that no other
code reads the waypoint tables of the geo database.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import duckdb

from comp_prep.geo.checks import BLOCKING


class StaleDatabaseError(RuntimeError):
    """The checked list changed since the database was built."""


@dataclass(frozen=True)
class SafeLandable:
    name: str
    code: str
    kind: str
    lat_deg: float
    lon_deg: float
    elevation_m: float | None  # as stated by the organisers
    terrain_m: float  # terrain model at the stated position
    runway_dir_deg: int | None
    runway_length_m: float | None
    warnings: list[str]  # non-blocking findings (e.g. "VERY SHORT") the caller must show


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else ""


def landables_for_safety(db_path: Path, checked_list: Path) -> list[SafeLandable]:
    if not db_path.exists():
        raise StaleDatabaseError(f"{db_path} does not exist; run `comp-prep geo` first")
    with duckdb.connect(str(db_path), read_only=True) as con:
        row = con.execute("SELECT sha256 FROM sources WHERE kind = 'checked list'").fetchone()
        if row is None or row[0] != file_sha256(checked_list):
            raise StaleDatabaseError(
                f"{checked_list} changed since the last run; run `comp-prep geo` again"
            )
        rows = con.execute(
            """
            SELECT name, code, kind, lat_deg, lon_deg, elevation_m, terrain_m, runway_dir_deg,
                   runway_length_m, finding_kinds, findings
            FROM waypoints
            WHERE landable AND checked = 'yes' AND terrain_m IS NOT NULL
              AND NOT list_has_any(finding_kinds, ?)
            ORDER BY name, code
            """,
            [sorted(BLOCKING)],
        ).fetchall()
    return [
        SafeLandable(
            name=r[0],
            code=r[1],
            kind=r[2],
            lat_deg=r[3],
            lon_deg=r[4],
            elevation_m=r[5],
            terrain_m=r[6],
            runway_dir_deg=r[7],
            runway_length_m=r[8],
            warnings=[f"{kind}: {reason}" for kind, reason in zip(r[9], r[10], strict=True)],
        )
        for r in rows
    ]
