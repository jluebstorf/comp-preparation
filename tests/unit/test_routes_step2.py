"""Spec 005 step 2: commit height, point of no return, routes between climb areas, traps.

Oracle tests with hand-checked numbers for the safety calculation (tests rule). Synthetic data.
Assumptions from ``sections/assumptions.toml``: arrival 300 m, terrain clearance 150 m, GPS
margin 30 m, terrain sampled every 25 m, points of no return every 500 m, highest start 4000 m.
The glide ratio is set to 30 here to make the arithmetic easy.
"""

from __future__ import annotations

import dataclasses
import itertools
import math
import re
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from comp_prep.cards.settings import read_settings as read_safety_settings
from comp_prep.geo.geometry import destination, distance_m
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable
from comp_prep.routes.commit import (
    FIELD_TOO_HIGH,
    NO_FIELDS,
    TERRAIN_UNKNOWN,
    RouteHeights,
    densify,
    path_required_height,
    route_heights,
)
from comp_prep.routes.flight import AIRFIELD_LANDING, ENGINE_SAVE, OUTLANDING, Event
from comp_prep.routes.grid import Grid
from comp_prep.routes.hops import Hop, extract_hops, resample
from comp_prep.routes.inputs import ClimbRow
from comp_prep.routes.network import (
    Area,
    Route,
    build_routes,
    climb_areas,
    distance_to_path_m,
    median_path,
)
from comp_prep.routes.routeview import NO_FIELD_TRAP, route_view
from comp_prep.routes.settings import Settings, read_settings

ROOT = Path(__file__).resolve().parents[2]
RATIO = 30.0
S = (42.50, 13.00)  # route start


def _east(metres: float, of: tuple[float, float] = S) -> tuple[float, float]:
    return destination(*of, 90.0, metres)


def _north(metres: float, of: tuple[float, float] = S) -> tuple[float, float]:
    return destination(*of, 0.0, metres)


SAFETY = read_safety_settings(ROOT / "sections" / "assumptions.toml")


def _routes_settings(**changes: object) -> Settings:
    return dataclasses.replace(read_settings(ROOT / "routes" / "settings.toml"), **changes)  # type: ignore[arg-type]


class Ground:
    """400 m everywhere; optionally a band of ``ridge_m`` between two distances east of S, and
    unknown terrain east of ``unknown_east_m``."""

    def __init__(
        self,
        ridge: tuple[float, float, float] | None = None,
        unknown_east_m: float | None = None,
    ):
        self.ridge = ridge
        self.unknown_east_m = unknown_east_m

    def heights_m(
        self, lats: np.ndarray, lons: np.ndarray, *, highest_corner: bool = False
    ) -> np.ndarray:
        east = (lons - S[1]) * distance_m(S[0], S[1], S[0], S[1] + 1.0)
        out = np.full(lats.shape, 400.0)
        if self.ridge is not None:
            low, high, height = self.ridge
            out = np.where((east >= low) & (east <= high), height, out)
        if self.unknown_east_m is not None:
            out = np.where(east > self.unknown_east_m, np.nan, out)
        return out


def _field(
    name: str, at: tuple[float, float], elevation: float = 400.0, **kw: object
) -> SafeLandable:
    values: dict[str, object] = {
        "name": name, "code": name, "kind": "outlanding field", "lat_deg": at[0],
        "lon_deg": at[1], "elevation_m": elevation, "terrain_m": elevation,
        "runway_dir_deg": None, "runway_length_m": None, "warnings": [],
        "source": "organisers", "basis": CHECKED_BY_PO, "colour": None,
        "emergency_only": False, "rating_note": "",
    }  # fmt: skip
    values.update(kw)
    return SafeLandable(**values)  # type: ignore[arg-type]


def _heights(
    path: list[tuple[float, float]],
    fields: list[SafeLandable],
    terrain: Ground | None = None,
    near_m: float = 3000.0,
) -> RouteHeights:
    # Ground stands in for the terrain model (same heights_m signature).
    return route_heights(path, fields, ratio=RATIO, terrain=terrain or Ground(),  # type: ignore[arg-type]
                         settings=SAFETY, near_m=near_m)  # fmt: skip


# --- commit height (oracle) --------------------------------------------------------------------


def test_commit_height_on_flat_ground_is_the_arrival_term_along_path_and_on_to_the_field() -> None:
    # 10 km path + 5 km on to the field: 400 + 300 + 15000/30 = 1200, + 30 GPS = 1230.
    path = [S, _east(10_000)]
    h = _heights(path, [_field("F", _east(15_000))])
    assert h.commit_m_msl == 1230 and h.limited_by == "arrival"
    assert h.commit_field is not None and h.commit_field.name == "F"
    assert h.field_from_end_m == pytest.approx(5000, abs=5)


def test_commit_height_follows_the_flown_path_not_the_straight_line() -> None:
    # 10 km east then 10 km north, field at the end: 400 + 300 + 20000/30 = 1366.7 + 30 = 1396.7
    # -> 1400 (rounded up). Straight from S it would be only 14.1 km.
    corner = _east(10_000)
    path = [S, corner, _north(10_000, corner)]
    h = _heights(path, [_field("F", _north(10_000, corner))])
    assert h.commit_m_msl == 1400


def test_a_ridge_on_the_way_decides_the_commit_height() -> None:
    # Ridge 1500 m from 4 to 5 km: 1500 + 150 + 5000/30 = 1816.7, + 30 = 1846.7 -> 1850.
    path = [S, _east(10_000)]
    h = _heights(path, [_field("F", _east(15_000))], Ground(ridge=(4000, 5000, 1500.0)))
    assert h.commit_m_msl == 1850 and h.limited_by == "terrain"


def test_path_required_height_is_exact_before_rounding() -> None:
    found = path_required_height([S, _east(10_000)], _field("F", _east(15_000)), ratio=RATIO,
                                 terrain=Ground(), settings=SAFETY)  # type: ignore[arg-type]  # fmt: skip
    assert found is not None
    assert found[0] == pytest.approx(1230.0, abs=0.5)


def test_best_field_needs_the_least_height_and_kat_c_is_never_the_target() -> None:
    near_high = _field("NEAR_HIGH", _east(11_000), elevation=1000.0)  # 1000+300+11000/30+30
    far_low = _field("FAR_LOW", _east(20_000))  # 400+300+20000/30+30 = 1396.7
    kat_c = _field("KAT_C", _east(10_500), emergency_only=True)
    h = _heights([S, _east(10_000)], [near_high, far_low, kat_c])
    assert h.commit_field is not None and h.commit_field.name == "FAR_LOW"
    assert h.commit_m_msl == 1400


def test_no_field_reachable_below_the_highest_start_means_no_commit_height() -> None:
    # 120 km on to the field: 400 + 300 + 130000/30 + 30 = 5363 m > 4000 m.
    h = _heights([S, _east(10_000)], [_field("FAR", _east(130_000))])
    assert h.commit_m_msl is None and h.no_field_reason == FIELD_TOO_HIGH.format(m=4000)
    assert _heights([S, _east(10_000)], []).no_field_reason == NO_FIELDS


def test_unknown_terrain_on_the_only_way_gives_no_commit_height() -> None:
    h = _heights([S, _east(10_000)], [_field("F", _east(15_000))], Ground(unknown_east_m=12_000))
    assert h.commit_m_msl is None and h.no_field_reason == TERRAIN_UNKNOWN and h.terrain_unknown


# --- point of no return (oracle) ---------------------------------------------------------------


def test_point_of_no_return_is_where_the_start_field_goes_out_of_reach() -> None:
    # Commit 1230 (unrounded). At x km: height left 1230 - x/30; needed to get back to the field
    # at S: 400 + 300 + x/30 + 30 = 730 + x/30. Equal at x = 7500 m.
    path = [S, _east(10_000)]
    h = _heights(path, [_field("HOME", S), _field("F", _east(15_000))])
    assert h.start_field is not None and h.start_field.name == "HOME"
    assert h.pnr_along_m == pytest.approx(7500, abs=1) and not h.pnr_whole_way
    assert h.pnr_point is not None
    assert distance_m(*S, *h.pnr_point) == pytest.approx(7500, abs=5)


def test_start_field_in_reach_the_whole_way_has_no_point_of_no_return() -> None:
    # The start area's best field is the target field itself, beyond the end.
    h = _heights([S, _east(10_000)], [_field("F", _east(15_000))])
    assert h.pnr_whole_way


def test_fields_along_the_path_include_kat_c_with_the_nearest_first() -> None:
    path = [S, _east(10_000)]
    near = _field("NEAR", _north(500, _east(5_000)))
    kat_c = _field("KATC", _north(2_000, _east(2_000)), emergency_only=True)
    far = _field("FAR", _north(5_000, _east(5_000)))
    h = _heights(path, [far, kat_c, near, _field("F", _east(15_000))])
    assert [f.name for f in h.fields_along] == ["NEAR", "KATC"]


def test_densify_keeps_both_ends_and_the_spacing() -> None:
    points = densify([S, _east(1_200)], 500.0)
    assert len(points) == 4 and points[0][2] == 0.0
    assert points[-1][2] == pytest.approx(1200, abs=2)


# --- routes between climb areas ----------------------------------------------------------------

DAY = date(2026, 8, 10)
A, B = S, _east(30_000)


def _climb(at: tuple[float, float], start: float) -> ClimbRow:
    return ClimbRow(start, start + 300, at[0], at[1], 600.0, 2.0, 2500.0, 14.0)


def _hop(fid: str, day: date, *, fast: bool = False, t0: float = 40_000.0,
         start_m: float | None = 2500.0) -> Hop:  # fmt: skip
    a, b = _climb(A, t0), _climb(B, t0 + 1300)
    path = (A, _north(1000, _east(15_000)), B)
    return Hop(fid, day, fast, a, b, a.end_utc_s, b.start_utc_s, path, start_m, 1500.0)


def _areas() -> list[Area]:
    return [Area(1, *A, 10), Area(2, *B, 10)]


def _routes(
    hops: list[Hop],
    failures: list[Event] | None = None,
    climbs: dict[str, list[ClimbRow]] | None = None,
) -> list[Route]:
    """build_routes with each flight's climbs taken from its hops unless given."""
    all_climbs: dict[str, list[ClimbRow]] = {}
    for h in hops:
        for c in (h.from_climb, h.to_climb):
            if c not in all_climbs.setdefault(h.flight_id, []):
                all_climbs[h.flight_id].append(c)
    all_climbs.update(climbs or {})
    return build_routes(_areas(), hops, failures or [], _routes_settings(), all_climbs)


FIVE_DAYS = [DAY, DAY, date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 12)]


def test_glides_by_five_flights_on_three_days_are_a_route_with_a_median_path() -> None:
    days = [DAY, DAY, date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 12)]
    hops = [_hop(f"f{i}", d, fast=i < 2) for i, d in enumerate(days)]
    (route,) = _routes(hops)
    assert route.name == "R1" and route.start.name == "T1" and route.end.name == "T2"
    assert route.flights == 5 and route.days == 3 and route.fast_flights == 2
    assert route.path == median_path([h.path for h in hops]) and route.reached_share == 1.0


def test_one_days_gaggle_is_not_a_route() -> None:
    hops = [_hop(f"f{i}", DAY) for i in range(8)]
    assert _routes(hops) == []


def test_one_flight_counts_once_per_route() -> None:
    days = [DAY, date(2026, 8, 11), date(2026, 8, 12), DAY]
    hops = [_hop(f"f{i}", d) for i, d in enumerate(days)]
    hops += [_hop("f0", DAY, t0=50_000.0)]  # the same flight again: still 4 flights
    assert _routes(hops) == []


def test_landing_out_on_the_way_lowers_the_reached_share() -> None:
    days = [DAY, DAY, date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 12)]
    hops = [_hop(f"f{i}", d) for i, d in enumerate(days)]
    loser = _hop("lost", DAY, t0=30_000.0)  # climbed twice in A, then landed halfway to B
    hops.append(dataclasses.replace(loser, to_climb=_climb(_north(2_000, A), 31_000)))
    failure = Event(OUTLANDING, DAY, *_east(14_000), "x", utc_s=33_000.0, flight_id="lost")
    (route,) = _routes(hops, [failure])
    assert route.failed == 1 and route.reached_share == pytest.approx(5 / 6)


def test_landing_out_after_the_route_counts_for_the_trap_warning() -> None:
    days = [DAY, DAY, date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 12)]
    hops = [_hop(f"f{i}", d) for i, d in enumerate(days)]
    after = [Event(kind, DAY, *_east(10_000, B), "x", utc_s=45_000.0, flight_id=f"f{i}")
             for i, kind in enumerate((OUTLANDING, ENGINE_SAVE, OUTLANDING))]  # fmt: skip
    far = Event(OUTLANDING, DAY, *_east(40_000, B), "x", utc_s=45_000.0, flight_id="f3")
    (route,) = _routes(hops, [*after, far])
    assert route.landed_out_after == 3  # the one 40 km beyond the end does not count
    heights = _heights(list(route.path), [_field("F", _east(5_000, B))])
    view = route_view(route, heights, _routes_settings())
    assert view.trap and view.trap_reasons == (
        "3 of 5 pilots landed out within 20 km after the end",
    )
    assert view.fast_start.flights == 0 and view.all_start.median_m_msl == 2500.0


def test_route_without_a_field_at_the_end_is_a_trap() -> None:
    days = [DAY, DAY, date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 12)]
    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(days)])
    view = route_view(route, _heights(list(route.path), []), _routes_settings())
    assert view.trap_reasons == (NO_FIELD_TRAP,)


def test_climb_areas_start_at_the_busiest_square_and_drop_rare_ones() -> None:
    grid = Grid.from_settings(_routes_settings())
    busy = [(f"f{i}", _climb(A, 40_000.0)) for i in range(6)]
    nearby = [(f"g{i}", _climb(_east(4_000), 40_000.0)) for i in range(2)]  # within 8 km of A
    rare = [("h1", _climb(_east(50_000), 40_000.0))]
    areas = climb_areas(busy + nearby + rare, grid, _routes_settings())
    assert len(areas) == 1 and areas[0].name == "T1" and areas[0].flights == 8
    assert distance_m(areas[0].lat_deg, areas[0].lon_deg, *A) < 1000


def test_distance_to_a_path_is_measured_to_its_segments() -> None:
    path = [S, _east(10_000)]
    assert distance_to_path_m(_north(2_000, _east(5_000)), path) == pytest.approx(2000, abs=5)
    assert distance_to_path_m(_east(12_000), path) == pytest.approx(2000, abs=5)


# --- hops ----------------------------------------------------------------------------------------


def test_resampled_path_is_evenly_spaced_along_the_flown_distance() -> None:
    lats = np.array([S[0], S[0], _north(2000)[0]])
    lons = np.array([S[1], _east(2000)[1], _east(2000)[1]])
    path = resample(lats, lons, 5)
    assert path is not None and len(path) == 5
    steps = [distance_m(*a, *b) for a, b in itertools.pairwise(path)]
    assert all(s == pytest.approx(1000, abs=10) for s in steps)
    assert resample(lats[:1], lons[:1], 5) is None


def test_hops_need_a_known_start_and_heights_from_trusted_logs() -> None:
    from igc_fixtures import Sim

    from comp_prep.flights.igc import Track

    sim = Sim().ground(60).tow(300).circle(200, 2.0).glide(300).circle(200, 2.0).glide(60)
    rows = sim.rows
    track = Track(None, np.array([r[0] for r in rows], dtype=float),
                  np.array([r[1] for r in rows]), np.array([r[2] for r in rows]),
                  np.array([r[3] for r in rows]), np.array([r[4] for r in rows]),
                  None, None, False, 0)  # fmt: skip
    t0 = float(rows[0][0])
    c1 = ClimbRow(t0 + 360, t0 + 560, 42.4, 12.9, 400.0, 2.0, 1600.0, 14.0)
    c2 = ClimbRow(t0 + 860, t0 + 1060, 42.4, 12.9, 400.0, 2.0, 1500.0, 14.5)
    kw = {"flight_id": "f", "day": DAY, "fast": True, "climbs": [c1, c2], "track": track,
          "path_points": 11}  # fmt: skip
    assert extract_hops(start_utc_s=None, gps=None, **kw) == []  # type: ignore[arg-type]
    (hop,) = extract_hops(start_utc_s=t0, gps=None, **kw)  # type: ignore[arg-type]
    assert hop.start_m_msl is None and len(hop.path) == 11
    assert hop.start_utc_s == c1.end_utc_s and hop.end_utc_s == c2.start_utc_s
    (trusted,) = extract_hops(start_utc_s=t0, gps=track.alt_gps_m, **kw)  # type: ignore[arg-type]
    i = int(np.argmin(abs(track.t_s - c1.end_utc_s)))
    assert trusted.start_m_msl == track.alt_gps_m[i]
    assert not math.isnan(trusted.arrival_m_msl or math.nan)


def test_route_appears_in_kml_and_csv_with_commit_height_return_point_and_fields(
    tmp_path: Path,
) -> None:
    from comp_prep.routes.output import (
        Maps,
        route_lines,
        used_styles_are_defined,
        write_kml,
        write_routes_csv,
    )

    days = [DAY, DAY, date(2026, 8, 11), date(2026, 8, 12), date(2026, 8, 12)]
    hops = [_hop(f"SECRETID{i}", d, fast=i < 3) for i, d in enumerate(days)]
    (route,) = _routes(hops)
    home, target = _field("HOME", A), _field("TARGET", _east(5_000, B), colour="green")
    view = route_view(route, _heights(list(route.path), [home, target]), _routes_settings())
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=[], single_events=[],
                routes=[view], assumptions="LS3 20 % worse.")  # fmt: skip

    write_kml(maps, Grid.from_settings(_routes_settings()), tmp_path / "r.kml", traffic_min=30,
              thermal_min=5)  # fmt: skip
    write_routes_csv(maps, tmp_path / "routes.csv")

    kml = (tmp_path / "r.kml").read_text(encoding="utf-8")
    assert used_styles_are_defined(kml) == set()  # else Google Earth shows plain yellow pins
    height = f"{view.heights.commit_m_msl:.0f} m"
    assert f"<name>T1 → T2 {height}</name>" in kml and "R1 no return" in kml
    assert "<name>T2</name>" in kml  # the end area is named, so the line's end can be found
    # The arrow at the end points roughly east (the last leg bends 1 km back south), the way flown.
    (heading,) = re.findall(r"<heading>(\d+)</heading>", kml)
    assert 85 <= int(heading) <= 100
    assert "<name>TARGET</name>" in kml and "#field_green" in kml
    text = " ".join(route_lines(view, maps.assumptions))
    assert "T1 -> T2" in text and "5 flights on 3 days (3 fast)" in text
    assert f"Commit height at the start: {height} (GPS), to TARGET" in text
    assert "never a safety height" in text and "Assumptions: LS3 20 % worse." in text
    rows = (tmp_path / "routes.csv").read_text(encoding="utf-8").splitlines()
    assert rows[1].startswith("R1,T1,T2,") and ",TARGET,5.0," in rows[1]
    assert "SECRETID" not in "\n".join(rows) and "SECRETID" not in kml


# --- review round 1 (step 2) ---------------------------------------------------------------------


def test_pilot_who_climbed_once_and_landed_out_on_the_way_lowers_the_reached_share() -> None:
    # Regression (review CRITICAL): one climb in A after the start, no glide from climb to climb,
    # landed halfway to B. It must count as not reached.
    hops = [_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)]
    landed = Event(OUTLANDING, DAY, *_east(14_000), "x", utc_s=33_000.0, flight_id="once")
    (route,) = _routes(hops, [landed], {"once": [_climb(A, 30_000.0)]})
    assert route.failed == 1 and route.reached_share == pytest.approx(5 / 6)


def test_landing_at_another_airfield_on_the_way_is_not_reaching_the_end() -> None:
    hops = [_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)]
    landed = Event(AIRFIELD_LANDING, DAY, *_east(12_000), "landed at X", utc_s=33_000.0,
                   flight_id="af", place="X")  # fmt: skip
    (route,) = _routes(hops, [landed], {"af": [_climb(A, 30_000.0)]})
    assert route.failed == 0 and route.failed_at_airfield == 1
    assert route.reached_share == pytest.approx(5 / 6)


def test_a_flight_that_reached_the_end_never_counts_as_failed_on_the_same_route() -> None:
    hops = [_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)]
    later = Event(OUTLANDING, DAY, *_east(14_000), "x", utc_s=60_000.0, flight_id="f0")
    (route,) = _routes(hops, [later], {"f0": [*_routes_climbs(hops[0]), _climb(A, 55_000.0)]})
    assert route.failed == 0 and route.reached_share == 1.0


def _routes_climbs(hop: Hop) -> list[ClimbRow]:
    return [hop.from_climb, hop.to_climb]


@pytest.mark.parametrize(
    ("flights", "landed", "trap"),
    [(15, 3, True), (16, 3, False), (5, 2, False), (5, 3, True)],
)
def test_trap_needs_twenty_percent_and_at_least_three_cases(
    flights: int, landed: int, trap: bool
) -> None:
    # 3 of 15 = 20 % -> trap; 3 of 16 = 18.75 % -> no; 2 of 5 = 40 % but only 2 cases -> no.
    days = [date(2026, 8, 10 + i % 3) for i in range(flights)]
    hops = [_hop(f"f{i}", d) for i, d in enumerate(days)]
    after = [Event(OUTLANDING, DAY, *_east(5_000, B), "x", utc_s=45_000.0, flight_id=f"f{i}")
             for i in range(landed)]  # fmt: skip
    (route,) = _routes(hops, after)
    view = route_view(route, _heights(list(route.path), [_field("F", _east(5_000, B))]),
                      _routes_settings())  # fmt: skip
    assert view.trap is trap


def test_fast_pilots_heights_are_printed_beside_the_commit_height_and_too_few_is_said() -> None:
    from comp_prep.routes.output import route_lines

    hops = [_hop(f"f{i}", d, fast=i < 3, start_m=2400.0 + 100 * i)
            for i, d in enumerate(FIVE_DAYS)]  # fmt: skip
    (route,) = _routes(hops)
    view = route_view(route, _heights(list(route.path), [_field("F", _east(5_000, B))]),
                      _routes_settings())  # fmt: skip
    text = " ".join(route_lines(view, ""))
    assert "fast pilots left at 2500 m (median of 3) and arrived at 1500 m (median of 3)" in text
    assert "all pilots left at 2600 m (median of 5) and arrived at 1500 m (median of 5)" in text
    few = [_hop(f"f{i}", d, fast=i < 2) for i, d in enumerate(FIVE_DAYS)]
    (route,) = _routes(few)
    view = route_view(route, _heights(list(route.path), []), _routes_settings())
    assert "fast pilots left at too few flights with known heights (2)" in " ".join(
        route_lines(view, "")
    )


def test_csv_says_in_words_when_the_point_of_no_return_is_at_the_start(tmp_path: Path) -> None:
    from comp_prep.routes.output import Maps, write_routes_csv

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])
    # "At the start" (e.g. unknown terrain on the way back) set directly: what the CSV says.
    reached = route_view(route, _heights(list(route.path), [_field("T", _east(2_000, B))]),
                         _routes_settings())  # fmt: skip
    view = dataclasses.replace(
        reached, heights=dataclasses.replace(reached.heights, pnr_along_m=None, pnr_whole_way=False)
    )
    no_field = route_view(route, _heights(list(route.path), []), _routes_settings())
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=[], single_events=[],
                routes=[view, no_field])  # fmt: skip
    write_routes_csv(maps, tmp_path / "routes.csv")
    text = (tmp_path / "routes.csv").read_text(encoding="utf-8")
    assert ",at the start," in text and ",n/a (no commit height)," in text


def test_engine_run_inside_a_glide_is_not_reaching_the_end() -> None:
    # Review round 2: f5 left A, started the engine on the way and then reached B.
    hops = [_hop(f"f{i}", d) for i, d in enumerate([*FIVE_DAYS, DAY])]
    motored = hops[5]
    engine = Event(ENGINE_SAVE, DAY, *_east(14_000), "engine", flight_id="f5",
                   utc_s=(motored.start_utc_s + motored.end_utc_s) / 2)  # fmt: skip
    (route,) = _routes(hops, [engine])
    assert route.flights == 5 and "f5" not in {h.flight_id for h in route.hops}
    assert route.failed == 1 and route.reached_share == pytest.approx(5 / 6)


def test_only_busy_routes_are_on_the_map_at_first(tmp_path: Path) -> None:
    from comp_prep.routes.output import Maps, used_styles_are_defined, write_kml

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])  # 5 flights
    view = route_view(route, _heights(list(route.path), [_field("T", _east(2_000, B))]),
                      _routes_settings())  # fmt: skip
    for minimum, shown in ((10, False), (5, True)):
        maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=[],
                    single_events=[], routes=[view], route_map_min=minimum)  # fmt: skip
        write_kml(maps, Grid.from_settings(_routes_settings()), tmp_path / "r.kml",
                  traffic_min=30, thermal_min=5)  # fmt: skip
        kml = (tmp_path / "r.kml").read_text(encoding="utf-8")
        assert used_styles_are_defined(kml) == set()
        line = kml[kml.index("<Placemark><name>R1</name>") :]
        assert line.startswith(f"<Placemark><name>R1</name><visibility>{int(shown)}</visibility>")


# --- B-044: one label per climb area -------------------------------------------------------------


def test_each_climb_area_has_one_label_listing_every_route_from_it_with_its_own_height(
    tmp_path: Path,
) -> None:
    from comp_prep.routes.output import Maps, used_styles_are_defined, write_kml

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])
    third = Area(3, *_north(20_000, B), 10)
    busy = dataclasses.replace(route, hops=route.hops * 3)  # 15 flights: listed first
    other = dataclasses.replace(route, number=2, end=third)
    target = _field("T", _east(2_000, B))
    v1 = route_view(busy, _heights(list(busy.path), [target]), _routes_settings())
    v2 = route_view(other, _heights(list(other.path), []), _routes_settings())  # no field: trap
    assert v1.heights.commit_m_msl is not None and v2.trap
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=[],
                single_events=[], routes=[v2, v1], route_map_min=5)  # fmt: skip

    write_kml(maps, Grid.from_settings(_routes_settings()), tmp_path / "r.kml", traffic_min=30,
              thermal_min=5)  # fmt: skip

    kml = (tmp_path / "r.kml").read_text(encoding="utf-8")
    assert used_styles_are_defined(kml) == set()
    label = f"T1 → T2 {v1.heights.commit_m_msl:.0f} m · T3 no field TRAP"
    names = re.findall(r"<name>([^<]*)</name>", kml)
    assert names.count(label) == 1 and "T2" in names and "T3" in names
    assert not any(
        n.startswith("R1 ") or n.startswith("R2 ") for n in names if "no return" not in n
    )
    start = kml.index(f"<name>{label}</name>")
    assert "#route_trap_label" in kml[start : kml.index("</Placemark>", start)]


def test_an_area_label_never_shows_a_height_other_than_each_routes_own() -> None:
    from comp_prep.routes.output import area_label

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])
    far = dataclasses.replace(route, number=2, end=Area(3, *_east(30_000, B), 10))
    low = route_view(route, _heights(list(route.path), [_field("N", _east(1_000, B))]),
                     _routes_settings())  # fmt: skip
    high = route_view(far, _heights(list(far.path), [_field("F", _east(31_000, B))]),
                      _routes_settings())  # fmt: skip
    assert low.heights.commit_m_msl is not None and high.heights.commit_m_msl is not None
    assert low.heights.commit_m_msl < high.heights.commit_m_msl

    text = area_label(route.start, [low, high])

    assert f"T2 {low.heights.commit_m_msl:.0f} m" in text
    assert f"T3 {high.heights.commit_m_msl:.0f} m" in text


def test_busy_and_quiet_routes_from_one_area_get_separate_labels_in_their_own_layers(
    tmp_path: Path,
) -> None:
    from comp_prep.routes.output import Maps, write_kml

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])  # 5 flights: quiet
    busy = dataclasses.replace(route, hops=route.hops * 2)  # 10 flights: busy
    quiet = dataclasses.replace(route, number=2, end=Area(3, *_north(20_000, B), 10))
    fields = [_field("T", _east(2_000, B)), _field("U", _north(21_000, B))]
    vb = route_view(busy, _heights(list(busy.path), fields), _routes_settings())
    vq = route_view(quiet, _heights(list(quiet.path), fields), _routes_settings())
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[], clusters=[],
                single_events=[], routes=[vb, vq], route_map_min=10)  # fmt: skip

    write_kml(maps, Grid.from_settings(_routes_settings()), tmp_path / "r.kml", traffic_min=30,
              thermal_min=5)  # fmt: skip

    kml = (tmp_path / "r.kml").read_text(encoding="utf-8")
    busy_label = f"T1 → T2 {vb.heights.commit_m_msl:.0f} m"
    quiet_label = f"T1 → T3 {vq.heights.commit_m_msl:.0f} m"
    shown = kml[kml.index("<name>Routes: 1 flown") : kml.index("<name>Routes: 1 more")]
    hidden = kml[kml.index("<name>Routes: 1 more") : kml.index("<name>Routes: points")]
    assert f"<name>{busy_label}</name><visibility>1</visibility>" in shown
    assert f"<name>{quiet_label}</name><visibility>0</visibility>" in hidden
    assert "T3" not in re.findall(r"<name>(T1[^<]*)</name>", shown)[0]
    assert "T2" not in re.findall(r"<name>(T1[^<]*)</name>", hidden)[0]


# --- B-044 tidy-up (PO screenshot): shared arrows, labels off danger symbols ---------------------


def test_lines_ending_together_the_same_way_share_one_arrow_but_a_trap_keeps_its_own() -> None:
    from comp_prep.routes.output import _arrows

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])
    v = route_view(route, _heights(list(route.path), [_field("T", _east(2_000, B))]),
                   _routes_settings())  # fmt: skip
    twin = dataclasses.replace(v, route=dataclasses.replace(route, number=2))
    back = dataclasses.replace(v, route=dataclasses.replace(route, number=3,
                                                            path=route.path[::-1]))  # fmt: skip
    trap = dataclasses.replace(twin, trap_reasons=("no usable field at the end",))

    assert len(_arrows([v, twin], True)) == 1
    assert len(_arrows([v, back], True)) == 2  # the other way: its own arrow at the other end
    arrows = _arrows([v, trap], True)
    assert len(arrows) == 2 and any("ff0045ff" in a for a in arrows)


def test_area_label_stays_at_the_centre_unless_a_danger_symbol_is_near_it() -> None:
    from comp_prep.routes.output import LABEL_CLEAR_M, label_position

    assert label_position(A, []) == A
    assert label_position(A, [_north(3_000)]) == A
    near = [_north(1_000)]

    moved = label_position(A, near)

    assert distance_m(*moved, *A) <= 4_000.0 + 1.0
    assert distance_m(*moved, *near[0]) >= LABEL_CLEAR_M


def test_kml_area_label_is_moved_off_a_danger_cluster(tmp_path: Path) -> None:
    from comp_prep.routes.maps import Cluster
    from comp_prep.routes.output import Maps, write_kml

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])
    v = route_view(route, _heights(list(route.path), [_field("T", _east(2_000, B))]),
                   _routes_settings())  # fmt: skip
    event = Event(OUTLANDING, DAY, A[0], A[1], "field")
    maps = Maps(traffic=[], thermals=[], thermals_before_start=[],
                clusters=[Cluster(OUTLANDING, A[0], A[1], (event, event))], single_events=[],
                routes=[v], route_map_min=5)  # fmt: skip

    write_kml(maps, Grid.from_settings(_routes_settings()), tmp_path / "r.kml", traffic_min=30,
              thermal_min=5)  # fmt: skip

    kml = (tmp_path / "r.kml").read_text(encoding="utf-8")
    start = kml.index("<name>T1 → T2")
    lon, lat = map(float, re.search(r"<coordinates>([^,]+),([^,]+),0", kml[start:]).groups())  # type: ignore[union-attr]
    assert distance_m(lat, lon, *A) >= 1_000.0


def test_arrow_points_from_the_lines_start_to_its_end_not_along_its_last_wobble() -> None:
    from comp_prep.routes.output import end_heading_deg

    path = [_east(1_000 * i) for i in range(20)] + [_north(300, _east(18_500))]  # last leg: back

    assert 80 <= end_heading_deg(path) <= 100


def test_lines_ending_at_one_spot_from_clearly_different_directions_keep_their_own_arrows() -> None:
    from comp_prep.routes.output import _arrows

    (route,) = _routes([_hop(f"f{i}", d) for i, d in enumerate(FIVE_DAYS)])  # flown west -> east
    v = route_view(route, _heights(list(route.path), [_field("T", _east(2_000, B))]),
                   _routes_settings())  # fmt: skip

    def arriving_from(bearing: float, number: int):  # type: ignore[no-untyped-def]
        start = destination(*B, bearing, 15_000)
        return dataclasses.replace(v, route=dataclasses.replace(route, number=number,
                                                                path=(start, B)))  # fmt: skip

    assert len(_arrows([v, arriving_from(0.0, 2)], True)) == 2  # from the north: 90° off
    assert len(_arrows([v, arriving_from(250.0, 3)], True)) == 1  # 20° off the same way


def test_commit_height_without_the_return_part_is_the_same_number() -> None:
    path = [S, _east(20_000)]
    fields = [_field("START", S), _field("END", _east(20_000))]
    full = _heights(path, fields)
    quick = route_heights(path, fields, ratio=RATIO, terrain=Ground(),  # type: ignore[arg-type]
                          settings=SAFETY, near_m=3000.0, with_return=False)  # fmt: skip
    assert quick.commit_m_msl == full.commit_m_msl
    assert quick.commit_field == full.commit_field
    assert quick.start_field is None and quick.pnr_point is None and not quick.pnr_whole_way
