"""``comp-prep geo``: load terrain, airspace and landables into ``data/geo/geo.duckdb``."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from pathlib import Path

import duckdb

from comp_prep.geo.checked_list import (
    GONE,
    CheckedListError,
    merge,
    read_checked_list,
    write_checked_list,
)
from comp_prep.geo.checks import (
    MAX_DISTANCE_FROM_RIETI_M,
    RIETI_LAT,
    RIETI_LON,
    apply_ratings,
    check_points,
    resolve_duplicates,
)
from comp_prep.geo.cup import CupError, Waypoint, read_cup
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.openair import OpenAirError, read_openair
from comp_prep.geo.ratings import Ratings, attach, read_ratings
from comp_prep.geo.report import rating_lines, summary_lines, write_suspicious
from comp_prep.geo.safety import (
    CHECKED_BY_PO,
    StaleDatabaseError,
    file_sha256,
    landables_for_safety,
)
from comp_prep.geo.store import Source, write_geo
from comp_prep.geo.terrain import Fetch, Terrain, TerrainError, fetch_https, tiles_for_box

TERRAIN_MARGIN_M = 20_000.0
_YEAR = re.compile(r"(20\d\d)")


class GeoInputError(ValueError):
    """The organisers' files cannot be found or are ambiguous."""


@dataclass(frozen=True)
class GeoInputs:
    cup: Path
    airspace: Path


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_openair(path: Path) -> bool:
    try:
        head = path.read_bytes()[:200_000].decode("utf-8", errors="replace")
    except OSError:
        return False
    return any(line.strip().upper().startswith("AC ") for line in head.splitlines())


def _newest(candidates: list[Path], what: str, flag: str) -> Path:
    if not candidates:
        raise GeoInputError(f"no {what} found in the competitions' downloads folders")
    years = {p: int(m.group(1)) if (m := _YEAR.search(p.parent.parent.name)) else 0
             for p in candidates}  # fmt: skip
    newest = max(years.values())
    chosen = sorted(p for p in candidates if years[p] == newest)
    distinct = {_sha(p): p for p in chosen}
    if len(distinct) > 1:
        names = ", ".join(str(p) for p in sorted(distinct.values()))
        raise GeoInputError(
            f"several different {what}s for {newest}: {names}; choose one with {flag}"
        )
    return chosen[0]


def find_inputs(inbox: Path, cup: Path | None = None, airspace: Path | None = None) -> GeoInputs:
    """The newest competition's files, unless chosen explicitly."""
    downloads = sorted(inbox.glob("*/downloads/*"))
    if cup is None:
        cups = [p for p in downloads if p.suffix.lower() == ".cup"]
        cup = _newest(cups, "waypoint file (.cup)", "--cup")
    if airspace is None:
        found = [p for p in downloads if p.suffix.lower() == ".txt" and _is_openair(p)]
        airspace = _newest(found, "airspace file (OpenAir)", "--airspace")
    return GeoInputs(cup, airspace)


RATINGS_FOLDERS = "streckenflug-*"


def find_ratings(inbox: Path) -> Path | None:
    """The streckenflug.at catalogue in the newest ``streckenflug-*`` folder, if there is one."""
    folders = sorted(p for p in inbox.glob(RATINGS_FOLDERS) if p.is_dir())
    if not folders:
        return None
    newest = folders[-1]
    found = sorted(p for p in newest.iterdir() if p.suffix.lower() in (".cupx", ".cup"))
    if not found:
        raise GeoInputError(f"{newest} has no streckenflug.at catalogue (.cupx or .cup)")
    cupx = [p for p in found if p.suffix.lower() == ".cupx"]
    chosen = cupx or found
    if len(chosen) > 1:
        names = ", ".join(p.name for p in chosen)
        raise GeoInputError(f"several catalogues in {newest}: {names}; choose one with --ratings")
    return chosen[0]


def terrain_tiles(landables: list[Waypoint]) -> list[tuple[int, int]]:
    near = [
        w
        for w in landables
        if distance_m(RIETI_LAT, RIETI_LON, w.lat_deg, w.lon_deg) <= MAX_DISTANCE_FROM_RIETI_M
    ]
    if not near:
        return []
    lat_min, lat_max = min(w.lat_deg for w in near), max(w.lat_deg for w in near)
    lon_min, lon_max = min(w.lon_deg for w in near), max(w.lon_deg for w in near)
    d_lat = TERRAIN_MARGIN_M / 111_000.0
    d_lon = d_lat / math.cos(math.radians(max(abs(lat_min), abs(lat_max))))
    return tiles_for_box(lat_min - d_lat, lat_max + d_lat, lon_min - d_lon, lon_max + d_lon)


def run_geo(
    *,
    inbox: Path,
    out: Path,
    checked_path: Path,
    cup: Path | None,
    airspace: Path | None,
    offline: bool,
    terrain_dir: Path,
    fetch: Fetch = fetch_https,
    ratings: Path | None = None,
) -> int:
    try:
        inputs = find_inputs(inbox, cup, airspace)
        cup_path, airspace_path = inputs.cup, inputs.airspace
        waypoints = read_cup(cup_path)
        ratings_path = ratings or find_ratings(inbox)
        rated = read_ratings(read_cup(ratings_path)) if ratings_path else Ratings([], [])
        airspace_file = read_openair(airspace_path)
        list_existed = checked_path.exists()
        existing = read_checked_list(checked_path)
    except (GeoInputError, CupError, OpenAirError, CheckedListError, OSError) as error:
        print(f"Cannot load terrain, airspace and landables: {error}")
        return 2
    except UnicodeDecodeError:
        print(f"Cannot read {checked_path}: save it as UTF-8 text (CSV UTF-8).")
        return 2

    landables = [w for w in waypoints.waypoints if w.landable]
    matched = attach(waypoints.waypoints, rated.ratings)
    terrain = Terrain(terrain_dir)
    try:
        all_landables = [w for w in matched.waypoints if w.landable]
        load = terrain.prepare(terrain_tiles(all_landables), offline=offline, fetch=fetch)
        points = apply_ratings(check_points(matched.waypoints, terrain), matched)
    except (OSError, TerrainError) as error:
        print(
            f"Terrain could not be prepared ({error}); nothing was written. Check free disk "
            f"space and that {terrain_dir} is not changed by another program, then run again."
        )
        return 2
    merged = merge(existing, landables)
    checked_yes = {e.key for e in merged.entries if e.checked == "yes" and e.status != GONE}
    points = resolve_duplicates(points, checked_yes)
    try:
        changed = write_checked_list(checked_path, merged.entries)
        sources = [
            Source("waypoints", str(cup_path), _sha(cup_path)),
            Source("airspace", str(airspace_path), _sha(airspace_path)),
            Source("checked list", str(checked_path), file_sha256(checked_path)),
        ]
        if ratings_path:
            sources.append(Source("ratings", str(ratings_path), _sha(ratings_path)))
        write_geo(
            out / "geo.duckdb",
            sources=sources,
            terrain=load,
            airspace=airspace_file,
            points=points,
            waypoint_problems=waypoints.problems,
            checked=merged.entries,
            rating_problems=rated.problems,
        )
        write_suspicious(
            points, merged.entries, out / "suspicious-fields.html", out / "suspicious-fields.csv"
        )
    except duckdb.IOException as error:
        print(f"Could not write {out}/geo.duckdb ({error}). Close other programs using it.")
        return 1
    except (OSError, duckdb.Error) as error:
        print(f"Could not write the results ({error}). Please report this message.")
        return 1
    for line in summary_lines(
        terrain=load,
        airspace=airspace_file,
        airspace_name=airspace_path.name,
        points=points,
        waypoint_problems=waypoints.problems,
        merge=merged,
    ):
        print(line)
    print(f"Waypoints from {cup_path.name}")
    usable = _usable(out, checked_path)
    for line in rating_lines(ratings_path, rated, matched, usable):
        print(line)
    state = "created new" if not list_existed else "updated" if changed else "unchanged"
    print(f"Checked list read and written: {checked_path.resolve()} ({state})")
    lost = [e.name for e in merged.entries if e.status == GONE and e.checked == "yes"]
    if lost:
        print(
            f"WARNING: {len(lost)} field(s) you marked yes are not in the organisers' file under "
            f"the same name and code, so they are not used: {', '.join(lost)}. Check that name and "
            "code were not changed when the list was saved."
        )
    print(f"Database: {out / 'geo.duckdb'}; suspicious fields: {out / 'suspicious-fields.html'}")
    problems = load.failed or airspace_file.problems or waypoints.problems or rated.problems
    return 1 if problems or usable is None else 0


def _usable(out: Path, checked_path: Path) -> dict[str, int] | None:
    """How many fields the safety function returns now, by basis (None: could not be counted).

    Only "the files changed meanwhile" is caught; any other error in the safety function is a
    bug and stops the run loudly.
    """
    try:
        safe = landables_for_safety(out / "geo.duckdb", checked_path)
    except (StaleDatabaseError, duckdb.IOException) as error:
        print(
            f"Could not count the usable fields ({error}). Run `comp-prep geo` again; if this "
            "repeats, report this message."
        )
        return None
    counts: dict[str, int] = {}
    for field in safe:
        key = CHECKED_BY_PO if field.basis == CHECKED_BY_PO else f"rated {field.colour}"
        counts[key] = counts.get(key, 0) + 1
    return counts
