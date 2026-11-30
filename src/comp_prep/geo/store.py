"""Write terrain, airspace and waypoint results to ``data/geo/geo.duckdb`` (git-ignored).

Rebuilt on every run (temporary file moved into place); the same inputs give the same database.
Landable fields for safety calculations must be read with
:func:`comp_prep.geo.safety.landables_for_safety`, never from these tables directly (guardrail test
``tests/guardrails/test_landables_only_via_safety_function.py``).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb

from comp_prep.geo.checked_list import Entry
from comp_prep.geo.checks import CheckedPoint
from comp_prep.geo.cup import ORGANISERS
from comp_prep.geo.openair import AirspaceFile, Level
from comp_prep.geo.terrain import TerrainLoad

_SCHEMA = """
CREATE TABLE sources (kind VARCHAR, file VARCHAR, sha256 VARCHAR);
CREATE TABLE terrain_tiles (tile VARCHAR, status VARCHAR, reason VARCHAR);
CREATE TABLE airspace_zones (line INTEGER, name VARCHAR, airspace_class VARCHAR,
    floor_raw VARCHAR, floor_value DOUBLE, floor_unit VARCHAR, floor_reference VARCHAR,
    ceiling_raw VARCHAR, ceiling_value DOUBLE, ceiling_unit VARCHAR, ceiling_reference VARCHAR,
    outline_lat_deg DOUBLE[], outline_lon_deg DOUBLE[]);
CREATE TABLE airspace_problems (line INTEGER, reason VARCHAR);
CREATE TABLE waypoints (line INTEGER, name VARCHAR, code VARCHAR, kind VARCHAR,
    landable BOOLEAN, lat_deg DOUBLE, lon_deg DOUBLE, elevation_m DOUBLE, terrain_m DOUBLE,
    runway_dir_deg INTEGER, runway_length_m DOUBLE, frequency VARCHAR, description VARCHAR,
    checked VARCHAR, checked_on VARCHAR, notes VARCHAR, finding_kinds VARCHAR[],
    findings VARCHAR[], source VARCHAR, rating_category VARCHAR, rating_year INTEGER,
    rating_name VARCHAR, rating_description VARCHAR);
CREATE TABLE waypoint_problems (line INTEGER, reason VARCHAR);
CREATE TABLE rating_problems (line INTEGER, reason VARCHAR);
"""


@dataclass(frozen=True)
class Source:
    kind: str  # "waypoints", "airspace", "checked list" or "ratings"
    file: str
    sha256: str


def _level(level: Level | None) -> list[object]:
    if level is None:
        return [None, None, None, None]
    return [level.raw, level.value, level.unit, level.reference]


def write_geo(
    path: Path,
    *,
    sources: list[Source],
    terrain: TerrainLoad,
    airspace: AirspaceFile,
    points: list[CheckedPoint],
    waypoint_problems: list[tuple[int, str]],
    checked: list[Entry],
    rating_problems: list[tuple[int, str]] | None = None,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.duckdb")
    if tmp.exists():
        tmp.unlink()
    status = {e.key: e for e in checked}
    with duckdb.connect(str(tmp)) as con:
        con.execute(_SCHEMA)
        _insert(con, "sources", [[s.kind, s.file, s.sha256] for s in sources])
        tiles: list[tuple[str, str, str | None]] = (
            [(t, "loaded", None) for t in terrain.loaded]
            + [(t, "sea (no tile)", None) for t in terrain.sea]
            + [(t, "failed", r) for t, r in terrain.failed.items()]
        )
        _insert(con, "terrain_tiles", [list(row) for row in sorted(tiles)])
        _insert(
            con,
            "airspace_zones",
            [
                [
                    z.line,
                    z.name,
                    z.airspace_class,
                    *_level(z.floor),
                    *_level(z.ceiling),
                    [round(p[0], 6) for p in z.points],
                    [round(p[1], 6) for p in z.points],
                ]
                for z in airspace.zones
            ],
        )
        _insert(con, "airspace_problems", [list(p) for p in airspace.problems])
        rows = []
        for p in points:
            wp = p.waypoint
            entry = (
                status.get((wp.name, wp.code)) if wp.landable and wp.source == ORGANISERS else None
            )
            rating = p.rating
            rows.append(
                [
                    wp.line,
                    wp.name,
                    wp.code,
                    wp.kind,
                    wp.landable,
                    wp.lat_deg,
                    wp.lon_deg,
                    wp.elevation_m,
                    None if p.terrain_m is None else round(p.terrain_m, 1),
                    wp.runway_dir_deg,
                    wp.runway_length_m,
                    wp.frequency,
                    wp.description,
                    entry.checked if entry else None,
                    entry.checked_on if entry else None,
                    entry.notes if entry else None,
                    p.kinds,
                    [f.reason for f in p.findings],
                    wp.source,
                    rating.category if rating else None,
                    rating.year if rating else None,
                    rating.field.name if rating else None,
                    rating.field.description if rating else None,
                ]
            )
        _insert(con, "waypoints", rows)
        _insert(con, "waypoint_problems", [list(p) for p in waypoint_problems])
        _insert(con, "rating_problems", [list(p) for p in rating_problems or []])
    tmp.replace(path)


def _insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[list[object]]) -> None:
    if not rows:
        return
    marks = ", ".join("?" for _ in rows[0])
    con.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)  # noqa: S608 (fixed names)
