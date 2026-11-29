"""Write flight-processing results to ``data/flights/flights.duckdb`` (git-ignored).

Rebuilt on every run (temporary file moved into place). Day values use only flights with
``reliable = true`` (no altitude or phase problems). Join with the catalogue by ``flight_id``
(competition|day|CN); flights not counted in the catalogue (practice, cancelled, ambiguous) join
via ``file`` = ``igc_files.file``. Heights: ``*_m`` = pressure + QNH (what
the instrument shows), ``*_gps_m`` = geometric GPS height above the geoid. Times are UTC seconds
after midnight plus a local (CEST) hour for convenience.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from comp_prep.flights.daystats import DayClimbTops, DayWind, local_hour
from comp_prep.flights.processing import ProcessingRun

_SCHEMA = """
CREATE TABLE flights (flight_id VARCHAR, file VARCHAR, contest_slug VARCHAR, day DATE,
    cn VARCHAR, scored BOOLEAN, wingspan_m DOUBLE, altitude_source VARCHAR,
    altitude_uncertain BOOLEAN, altitude_notes VARCHAR[], takeoff_local_h DOUBLE,
    release_local_h DOUBLE, landing_local_h DOUBLE, circling_pct DOUBLE, avg_climb_mps DOUBLE,
    avg_glide_ratio DOUBLE, cruise_kmh DOUBLE, max_alt_m DOUBLE,
    min_alt_after_release_m DOUBLE, n_climbs INTEGER, n_engine_signals INTEGER,
    warm_air_offset_m DOUBLE, qnh_hpa DOUBLE, reliable BOOLEAN, problems VARCHAR[],
    notes VARCHAR[]);
CREATE TABLE climbs (flight_id VARCHAR, day DATE, start_utc_s DOUBLE, end_utc_s DOUBLE,
    start_local_h DOUBLE, lat_deg DOUBLE, lon_deg DOUBLE, base_m DOUBLE, top_m DOUBLE,
    top_gps_m DOUBLE, gain_m DOUBLE, climb_mps DOUBLE, duration_s DOUBLE, mean_alt_m DOUBLE,
    total_turn_deg DOUBLE, wind_from_deg DOUBLE, wind_kmh DOUBLE);
CREATE TABLE glides (flight_id VARCHAR, day DATE, start_utc_s DOUBLE, end_utc_s DOUBLE,
    start_lat_deg DOUBLE, start_lon_deg DOUBLE, end_lat_deg DOUBLE, end_lon_deg DOUBLE,
    alt_start_m DOUBLE, alt_end_m DOUBLE, distance_km DOUBLE, glide_ratio DOUBLE,
    speed_kmh DOUBLE);
CREATE TABLE engine_signals (flight_id VARCHAR, start_utc_s DOUBLE, end_utc_s DOUBLE,
    alt_start_m DOUBLE, alt_end_m DOUBLE);
CREATE TABLE day_wind (day DATE, band_low_m INTEGER, window_start_local_h INTEGER,
    wind_from_deg DOUBLE, wind_kmh DOUBLE, steadiness DOUBLE, n_climbs INTEGER,
    n_flights INTEGER, weak BOOLEAN, variable BOOLEAN);
CREATE TABLE day_climb_tops (day DATE, window_start_local_h INTEGER, median_top_m DOUBLE,
    top10_m DOUBLE, n_climbs INTEGER, n_flights INTEGER, weak BOOLEAN, label VARCHAR);
CREATE TABLE problems (file VARCHAR, reason VARCHAR);
"""


def write_flights(
    run: ProcessingRun, winds: list[DayWind], tops: list[DayClimbTops], path: Path
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.duckdb")
    if tmp.exists():
        tmp.unlink()
    with duckdb.connect(str(tmp)) as con:
        con.execute(_SCHEMA)
        _insert(
            con,
            "flights",
            [
                [
                    f.flight_id,
                    f.file,
                    f.key.contest_slug,
                    f.key.day,
                    f.key.cn,
                    f.scored,
                    f.wingspan_m,
                    f.altitude.source,
                    f.altitude.uncertain,
                    list(f.altitude.reasons),
                    local_hour(f.phases.takeoff_s),
                    local_hour(f.phases.release_s),
                    local_hour(f.phases.landing_s),
                    f.circling_pct,
                    f.avg_climb_mps,
                    f.avg_glide_ratio,
                    f.cruise_kmh,
                    f.max_alt_m,
                    f.min_alt_after_release_m,
                    len(f.phases.climbs),
                    len(f.phases.engine_runs),
                    f.warm_air_offset_m,
                    f.qnh_hpa,
                    f.reliable,
                    list(f.problems),
                    list(f.notes),
                ]
                for f in run.flights
            ],
        )
        _insert(
            con,
            "climbs",
            [
                [
                    f.flight_id,
                    f.key.day,
                    c.start_s,
                    c.end_s,
                    local_hour(c.start_s),
                    c.lat_deg,
                    c.lon_deg,
                    c.base_m,
                    c.top_m,
                    c.top_gps_m,
                    c.gain_m,
                    c.climb_mps,
                    c.duration_s,
                    c.mean_alt_m,
                    c.total_turn_deg,
                    c.wind_from_deg,
                    c.wind_kmh,
                ]
                for f in run.flights
                for c in f.phases.climbs
            ],
        )
        _insert(
            con,
            "glides",
            [
                [
                    f.flight_id,
                    f.key.day,
                    g.start_s,
                    g.end_s,
                    g.start_lat_deg,
                    g.start_lon_deg,
                    g.end_lat_deg,
                    g.end_lon_deg,
                    g.alt_start_m,
                    g.alt_end_m,
                    g.distance_km,
                    g.glide_ratio,
                    g.speed_kmh,
                ]
                for f in run.flights
                for g in f.phases.glides
            ],
        )
        _insert(
            con,
            "engine_signals",
            [
                [f.flight_id, e.start_s, e.end_s, e.alt_start_m, e.alt_end_m]
                for f in run.flights
                for e in f.phases.engine_runs
            ],
        )
        _insert(
            con,
            "day_wind",
            [
                [
                    w.day,
                    w.band_low_m,
                    w.window_start_local_h,
                    w.wind_from_deg,
                    w.wind_kmh,
                    w.steadiness,
                    w.n_climbs,
                    w.n_flights,
                    w.weak,
                    w.variable,
                ]
                for w in winds
            ],
        )
        _insert(
            con,
            "day_climb_tops",
            [
                [
                    t.day,
                    t.window_start_local_h,
                    t.median_top_m,
                    t.top10_m,
                    t.n_climbs,
                    t.n_flights,
                    t.weak,
                    "climb tops (lower bound for cloudbase)",
                ]
                for t in tops
            ],
        )
        _insert(con, "problems", [[file, reason] for file, reason in run.problems])
    tmp.replace(path)


def _insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[list[object]]) -> None:
    if not rows:
        return
    placeholders = ", ".join("?" for _ in rows[0])
    con.executemany(f"INSERT INTO {table} VALUES ({placeholders})", rows)  # noqa: S608 - constant table
