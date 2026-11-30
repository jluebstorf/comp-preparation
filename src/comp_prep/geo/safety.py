"""The only way to get landable fields for a safety calculation (spec 003, AC6 and AC11).

A field is returned only if it has no blocking finding (impossible position, duplicate, unknown
terrain height), its terrain height is known, the PO has not marked it ``unusable``, and either

- the PO marked it ``checked = yes`` in ``landables/checked.csv``, or
- it has a streckenflug.at rating whose position the terrain model confirms (no "rating not
  confirmed" finding) — ADR-0010, until the PO's manual pass before the competition.

The field height of a returned field is the terrain model at its position: the position is
confirmed (by the PO or by catalogue and terrain agreeing), and the stated heights are rough.
If the checked list was edited after the last ``comp-prep geo`` run, this refuses to answer until
the command has been run again, so a field the PO has just un-checked is never used from an older
database.

Guardrail: ``tests/guardrails/test_landables_only_via_safety_function.py`` proves that no other
code reads the waypoint tables of the geo database.

``airfields_for_flight_ends`` is the one other reader: positions of airfields and gliding sites,
only to tell where a *past* flight ended (spec 005 danger map). It returns no field data that a
safety calculation could use (no height, no runway, no check status).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

import duckdb

from comp_prep.geo.checked_list import UNUSABLE
from comp_prep.geo.checks import BLOCKING, IMPOSSIBLE, RATING_UNCONFIRMED
from comp_prep.geo.ratings import COLOUR

CHECKED_BY_PO = "checked by you"


class StaleDatabaseError(RuntimeError):
    """The checked list changed since the database was built."""


@dataclass(frozen=True)
class SafeLandable:
    name: str
    code: str
    kind: str
    lat_deg: float
    lon_deg: float
    elevation_m: float | None  # as stated in the source file (organisers or catalogue)
    terrain_m: float  # terrain model at the position
    runway_dir_deg: int | None
    runway_length_m: float | None
    warnings: list[str]  # non-blocking findings (e.g. "VERY SHORT") the caller must show
    source: str  # "organisers" or "streckenflug.at"
    basis: str  # "checked by you" or "rated by streckenflug.at 2021 (Kat A), not checked by you"
    colour: str | None  # rating colour: "green", "yellow", "red" (None: no rating)
    emergency_only: bool  # Kat C: never a planned destination, only the last option
    rating_note: str  # the catalogue's description for Kat B and C fields (to show), else ""

    @property
    def field_elevation_m(self) -> float:
        """Height of the field for safety calculations: the terrain model at its position."""
        return self.terrain_m


@dataclass(frozen=True)
class AirfieldPosition:
    """Where an airfield or gliding site is. Never a destination for a safety height."""

    name: str
    lat_deg: float
    lon_deg: float


AIRFIELD_KINDS = ("airfield (paved)", "airfield (grass)", "gliding site")


def airfields_for_flight_ends(db_path: Path) -> list[AirfieldPosition]:
    """Airfields and gliding sites of the organisers' file (impossible positions left out), to
    tell whether a past flight ended at an airfield (spec 005, AC3). Not for safety heights: use
    ``landables_for_safety``."""
    if not db_path.exists():
        raise StaleDatabaseError(f"{db_path} does not exist; run `comp-prep geo` first")
    with duckdb.connect(str(db_path), read_only=True) as con:
        rows = con.execute(
            "SELECT name, lat_deg, lon_deg FROM waypoints "
            "WHERE source = 'organisers' AND list_contains(?, kind) "
            "AND NOT list_contains(finding_kinds, ?) ORDER BY name, lat_deg, lon_deg",
            [list(AIRFIELD_KINDS), IMPOSSIBLE],
        ).fetchall()
    return [AirfieldPosition(str(r[0]), float(r[1]), float(r[2])) for r in rows]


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
                   runway_length_m, finding_kinds, findings, source, checked, rating_category,
                   rating_year, rating_description
            FROM waypoints
            WHERE landable AND terrain_m IS NOT NULL
              AND NOT list_has_any(finding_kinds, ?)
              AND coalesce(checked, '') <> ?
              AND (checked = 'yes'
                   OR (rating_category IS NOT NULL
                       AND NOT list_contains(finding_kinds, ?)))
            ORDER BY name, code, source
            """,
            [sorted(BLOCKING), UNUSABLE, RATING_UNCONFIRMED],
        ).fetchall()
    return [_landable(r) for r in rows]


def _landable(r: tuple[object, ...]) -> SafeLandable:
    category = r[13]
    by_po = r[12] == "yes"
    if by_po:
        basis = CHECKED_BY_PO
    else:
        basis = f"rated by streckenflug.at {r[14]} (Kat {category}), not checked by you"
    note = str(r[15] or "") if category in ("B", "C") else ""
    return SafeLandable(
        name=str(r[0]),
        code=str(r[1]),
        kind=str(r[2]),
        lat_deg=float(r[3]),  # type: ignore[arg-type]
        lon_deg=float(r[4]),  # type: ignore[arg-type]
        elevation_m=None if r[5] is None else float(r[5]),  # type: ignore[arg-type]
        terrain_m=float(r[6]),  # type: ignore[arg-type]
        runway_dir_deg=None if r[7] is None else int(r[7]),  # type: ignore[call-overload]
        runway_length_m=None if r[8] is None else float(r[8]),  # type: ignore[arg-type]
        warnings=[f"{k}: {why}" for k, why in zip(r[9], r[10], strict=True)],  # type: ignore[call-overload]
        source=str(r[11]),
        basis=basis,
        colour=COLOUR.get(str(category)) if category else None,
        emergency_only=category == "C",
        rating_note=note,
    )
