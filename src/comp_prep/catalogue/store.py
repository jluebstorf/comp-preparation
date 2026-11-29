"""Write the catalogue to a local DuckDB file under ``data/`` (git-ignored).

The file is replaced on every run so it always matches the inbox exactly.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from comp_prep.catalogue.builder import (
    Catalogue,
    FlightKey,
    flight_glider,
    flight_id,
    flight_span,
    handicap_scale,
    handicap_value,
)
from comp_prep.catalogue.gliders import wingspan_m

_SCHEMA = """
CREATE TABLE contests (slug VARCHAR PRIMARY KEY, soaringspot_id INTEGER, name VARCHAR,
    location VARCHAR, dates_text VARCHAR, year INTEGER);
CREATE TABLE overview (contest_slug VARCHAR, class_slug VARCHAR, class_name VARCHAR, day DATE,
    task_number INTEGER, no_task BOOLEAN, cancelled BOOLEAN, daily_path VARCHAR,
    task_path VARCHAR);
CREATE TABLE task_days (contest_slug VARCHAR, class_slug VARCHAR, class_name VARCHAR,
    task_number INTEGER, day DATE, result_status VARCHAR, cancelled BOOLEAN, task_type VARCHAR,
    distance_km DOUBLE, distance_min_km DOUBLE, distance_max_km DOUBLE, duration_text VARCHAR,
    turnpoints VARCHAR[], daily_path VARCHAR);
CREATE TABLE flights (flight_id VARCHAR PRIMARY KEY, contest_slug VARCHAR, day DATE,
    cn VARCHAR, glider VARCHAR, wingspan_m DOUBLE, wingspan_source VARCHAR, classes VARCHAR[]);
CREATE TABLE results (flight_id VARCHAR, contest_slug VARCHAR, class_slug VARCHAR,
    task_number INTEGER, day DATE,
    rank_text VARCHAR, status VARCHAR, cn VARCHAR, pilot VARCHAR, club VARCHAR, glider VARCHAR,
    wingspan_m DOUBLE, handicap_raw VARCHAR, handicap_value DOUBLE, handicap_scale VARCHAR,
    start_time VARCHAR, finish_time VARCHAR, duration_s INTEGER, speed_kmh DOUBLE,
    distance_km DOUBLE, points INTEGER, notes VARCHAR[], igc_path VARCHAR);
CREATE TABLE pilots (contest_slug VARCHAR, class_name VARCHAR, cn VARCHAR, pilot VARCHAR,
    club VARCHAR, glider VARCHAR, wingspan_m DOUBLE, handicap_raw VARCHAR,
    handicap_value DOUBLE, handicap_scale VARCHAR);
CREATE TABLE task_points (contest_slug VARCHAR, class_slug VARCHAR, task_number INTEGER,
    day DATE, point_index INTEGER, name VARCHAR, lat_deg DOUBLE, lon_deg DOUBLE,
    elevation_m DOUBLE, point_type VARCHAR, zone VARCHAR);
CREATE TABLE task_notes (contest_slug VARCHAR, class_slug VARCHAR, task_number INTEGER,
    day DATE, qnh_hpa INTEGER, no_start_before VARCHAR, inactive_airspaces VARCHAR,
    notes VARCHAR[]);
CREATE TABLE igc_files (file VARCHAR, contest_slug VARCHAR, day DATE, cn VARCHAR,
    warning VARCHAR, notes VARCHAR[]);
"""


def write_catalogue(catalogue: Catalogue, path: Path) -> None:
    """Build into a temporary file and move it into place, so a failure part-way never leaves
    the PO without the previous catalogue."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.duckdb")
    if tmp.exists():
        tmp.unlink()
    with duckdb.connect(str(tmp)) as con:
        con.execute(_SCHEMA)
        _insert(
            con,
            "contests",
            [
                [c.slug, c.soaringspot_id, c.name, c.location, c.dates_text, c.year]
                for c in catalogue.contests.values()
            ],
        )
        _insert(
            con,
            "overview",
            [
                [
                    e.contest_slug,
                    e.class_slug,
                    e.class_name,
                    e.day,
                    e.task_number,
                    e.no_task,
                    e.cancelled,
                    e.daily_path,
                    e.task_path,
                ]
                for e in catalogue.overview.values()
            ],
        )
        _insert(
            con,
            "task_days",
            [
                [
                    d.contest_slug,
                    d.class_slug,
                    d.class_name,
                    d.task_number,
                    d.day,
                    d.result_status,
                    d.cancelled,
                    d.task_type,
                    d.distance_km,
                    d.distance_min_km,
                    d.distance_max_km,
                    d.duration_text,
                    list(d.turnpoints),
                    d.daily_path,
                ]
                for d in catalogue.task_days.values()
            ],
        )
        _insert(
            con,
            "results",
            [
                [
                    flight_id(FlightKey(r.contest_slug, r.day, r.cn.upper())),
                    r.contest_slug,
                    r.class_slug,
                    r.task_number,
                    r.day,
                    r.rank_text,
                    r.status,
                    r.cn,
                    r.pilot,
                    r.club,
                    r.glider,
                    wingspan_m(r.glider),
                    r.handicap_raw,
                    handicap_value(r.handicap_raw),
                    handicap_scale(r.handicap_raw),
                    r.start_time,
                    r.finish_time,
                    r.duration_s,
                    r.speed_kmh,
                    r.distance_km,
                    r.points,
                    list(r.notes),
                    r.igc_path,
                ]
                for r in catalogue.results.values()
            ],
        )
        _insert(
            con,
            "pilots",
            [
                [
                    p.contest_slug,
                    p.class_name,
                    p.cn,
                    p.pilot,
                    p.club,
                    p.glider,
                    wingspan_m(p.glider),
                    p.handicap_raw,
                    handicap_value(p.handicap_raw),
                    handicap_scale(p.handicap_raw),
                ]
                for p in catalogue.pilots.values()
            ],
        )
        _insert(
            con,
            "flights",
            [
                [
                    flight_id(key),
                    key.contest_slug,
                    key.day,
                    key.cn,
                    flight_glider(results),
                    *flight_span(catalogue, results),
                    [r.class_slug for r in results],
                ]
                for key, results in catalogue.flights().items()
            ],
        )
        _insert(
            con,
            "task_points",
            [
                [
                    t.contest_slug,
                    t.class_slug,
                    t.task_number,
                    t.day,
                    index,
                    p.name,
                    p.lat_deg,
                    p.lon_deg,
                    p.elevation_m,
                    p.point_type,
                    p.zone,
                ]
                for t in catalogue.task_details.values()
                for index, p in enumerate(t.points)
            ],
        )
        _insert(
            con,
            "task_notes",
            [
                [
                    t.contest_slug,
                    t.class_slug,
                    t.task_number,
                    t.day,
                    t.qnh_hpa,
                    t.no_start_before,
                    t.inactive_airspaces,
                    list(t.notes),
                ]
                for t in catalogue.task_details.values()
            ],
        )
        _insert(
            con,
            "igc_files",
            [
                [m.file, m.key.contest_slug, m.key.day, m.key.cn, m.warning, list(m.notes)]
                for m in catalogue.igc_matches
            ],
        )

    tmp.replace(path)


def _insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[list[object]]) -> None:
    if not rows:
        return
    placeholders = ", ".join("?" for _ in rows[0])
    con.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)  # noqa: S608 - table is a constant in this module; values are bound as ? parameters
