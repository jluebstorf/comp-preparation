"""Spec 006 step 2a (AC10-AC12): AAT areas, turn choices, fitting the time, shorten / extend.

Synthetic world on flat ground (400 m), glide ratio 30, as in ``test_task_planner``: climb areas
T1 (0 km), T2 (20 km east), T3 (40 km east); known routes T1<->T2<->T3; checked fields at 0, 20
and 40 km. Hand-checked: a glide of L km to a field at 400 m needs 400 + 300 + L*1000/30 + 30 m.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from comp_prep.cards.settings import read_settings as read_safety_settings
from comp_prep.geo.geometry import destination, distance_m, inside_area, within_sides
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable
from comp_prep.routes.network_file import NetArea, NetRoute, Network
from comp_prep.routes.turns import TurnSpot
from comp_prep.task.aat import (
    CLIMB_AREA,
    DEPTH,
    FARTHER,
    NEARER,
    PLANNED,
    TURN_SPOT,
    AatPlanner,
    AatSettings,
    TurnChoice,
    fit_to_time,
    hm,
    planned_distance_m,
    turn_choices,
)
from comp_prep.task.areas import areas_of, mean_bearing
from comp_prep.task.model import (
    CYLINDER,
    FINISH,
    LINE,
    SECTOR,
    START,
    SYMMETRIC,
    TO_NEXT,
    TURN,
    Task,
    TaskFileError,
    TaskPoint,
    Zone,
)
from comp_prep.task.planner import Planner

ROOT = Path(__file__).resolve().parents[2]
SAFETY = read_safety_settings(ROOT / "sections" / "assumptions.toml")
RATIO = 30.0
ORIGIN = (42.50, 13.00)


def _east(km: float, north_km: float = 0.0) -> tuple[float, float]:
    p = destination(*ORIGIN, 90.0, km * 1000) if km else ORIGIN
    return destination(*p, 0.0, north_km * 1000) if north_km else p


class Flat:
    def heights_m(
        self, lats: np.ndarray, lons: np.ndarray, *, highest_corner: bool = False
    ) -> np.ndarray:
        return np.full(np.shape(lats), 400.0)


def _field(name: str, at: tuple[float, float]) -> SafeLandable:
    return SafeLandable(
        name=name, code=name, kind="outlanding field", lat_deg=at[0], lon_deg=at[1],
        elevation_m=400.0, terrain_m=400.0, runway_dir_deg=None, runway_length_m=None,
        warnings=[], source="organisers", basis=CHECKED_BY_PO, colour=None,
        emergency_only=False, rating_note="",
    )  # fmt: skip


def _area(name: str, at: tuple[float, float]) -> NetArea:
    return NetArea(name, at[0], at[1], 20, 3000.0, 3500.0, 30)


def _route(name: str, a: NetArea, b: NetArea) -> NetRoute:
    mid = ((a.lat_deg + b.lat_deg) / 2, (a.lon_deg + b.lon_deg) / 2)
    path = ((a.lat_deg, a.lon_deg), mid, (b.lat_deg, b.lon_deg))
    return NetRoute(name, a.name, b.name, path, 10, 4, 5, 1.0, (), 1500.0, 5)


def _network(spots: tuple[TurnSpot, ...] = ()) -> Network:
    t1, t2, t3 = _area("T1", _east(0)), _area("T2", _east(20)), _area("T3", _east(40))
    routes = [_route("R1", t1, t2), _route("R2", t2, t3), _route("R3", t3, t2),
              _route("R4", t2, t1)]  # fmt: skip
    return Network({a.name: a for a in (t1, t2, t3)}, routes, [], list(spots), 120.0, 10)


FIELDS = [_field("FA", _east(0)), _field("FB", _east(20)), _field("FC", _east(40))]


def _aat(zone: Zone, centre_km: float = 40.0, min_time_s: float = 1800.0) -> Task:
    return Task(
        "AAT day",
        (
            TaskPoint(START, "S", *_east(-5), Zone(LINE, 5000.0)),
            TaskPoint(TURN, "TP", *_east(centre_km), zone),
            TaskPoint(FINISH, "F", *_east(-5), Zone(CYLINDER, 3000.0)),
        ),
        True,
        min_time_s,
    )


def _planner(task: Task, speed_kmh: float = 120.0, network: Network | None = None) -> AatPlanner:
    return AatPlanner(task, network or _network(), FIELDS, speed_kmh=speed_kmh, speed_note="test",
                      ratio=RATIO, terrain=Flat(), safety=SAFETY)  # type: ignore[arg-type]  # fmt: skip


# --- geometry --------------------------------------------------------------------------------


def test_sides_run_clockwise_and_may_cross_north() -> None:
    assert within_sides(90.0, 0.0, 180.0) and not within_sides(270.0, 0.0, 180.0)
    assert within_sides(10.0, 300.0, 60.0) and not within_sides(90.0, 300.0, 60.0)


def test_inside_an_area_respects_radius_hole_and_sides() -> None:
    centre = _east(40)
    assert inside_area(*_east(50), centre, 15000.0)
    assert not inside_area(*_east(60), centre, 15000.0)
    assert not inside_area(*_east(42), centre, 15000.0, inner_m=5000.0)
    assert inside_area(*_east(50), centre, 15000.0, sides=(0.0, 180.0))
    assert not inside_area(*_east(30), centre, 15000.0, sides=(0.0, 180.0))


def test_mean_bearing_halfway_and_opposite() -> None:
    assert mean_bearing(350.0, 30.0) == pytest.approx(10.0)
    assert mean_bearing(90.0, 270.0) is None


# --- areas (AC10) ----------------------------------------------------------------------------


def test_cylinder_depth_line_points_away_from_both_legs() -> None:
    (area,) = areas_of(_aat(Zone(CYLINDER, 15000.0)))
    assert area.axis_deg == pytest.approx(90.0, abs=0.5)  # start and finish lie to the west
    points = dict(area.depth_points((0.0, 0.5, 1.0)))
    assert distance_m(*points[0.0], *_east(25)) < 50  # near edge
    assert distance_m(*points[0.5], *_east(40)) < 50  # the centre
    assert distance_m(*points[1.0], *_east(55)) < 50  # full depth


def test_sector_with_known_sides_is_read_and_its_depth_follows_its_middle() -> None:
    (area,) = areas_of(_aat(Zone(SECTOR, 15000.0, start_radial_deg=0.0, end_radial_deg=180.0)))
    assert area.sides == (0.0, 180.0) and area.axis_deg == pytest.approx(90.0)
    assert area.contains(_east(50)) and not area.contains(_east(30))
    points = dict(area.depth_points((0.0, 1.0)))
    full_depth = destination(*_east(40), 90.0, 15000.0)  # along the sector's middle (90 deg)
    assert distance_m(*points[0.0], *_east(40)) < 1 and distance_m(*points[1.0], *full_depth) < 1


def test_symmetric_sector_opens_away_from_both_legs() -> None:
    zone = Zone(SECTOR, 15000.0, orientation=SYMMETRIC, half_angle_deg=45.0)
    (area,) = areas_of(_aat(zone))
    assert area.sides is not None
    assert area.sides[0] == pytest.approx(45.0, abs=0.5)
    assert area.sides[1] == pytest.approx(135.0, abs=0.5)


@pytest.mark.parametrize(
    "zone",
    [Zone(LINE, 5000.0), Zone(SECTOR, 15000.0), Zone(SECTOR, 15000.0, orientation=TO_NEXT,
                                                    half_angle_deg=45.0)],
)  # fmt: skip
def test_area_shape_it_cannot_read_is_refused(zone: Zone) -> None:
    with pytest.raises(TaskFileError, match="only cylinders and sectors with known sides"):
        areas_of(_aat(zone))


def test_room_to_the_edge() -> None:
    (area,) = areas_of(_aat(Zone(CYLINDER, 15000.0)))
    assert area.room_m(_east(40)) == pytest.approx(15000.0, abs=50)
    assert area.room_m(_east(52)) == pytest.approx(3000.0, abs=50)
    assert area.room_m(_east(60)) == 0.0


# --- turn choices (AC11) ---------------------------------------------------------------------


def test_turn_choices_are_climb_areas_turn_spots_and_depth_points() -> None:
    spot = TurnSpot("S1", *_east(46), flights=7, days=3)
    far_spot = TurnSpot("S2", *_east(80), flights=9, days=4)
    (area,) = areas_of(_aat(Zone(CYLINDER, 15000.0)))

    choices = turn_choices(area, _network((spot, far_spot)), AatSettings())

    kinds = {c.name: c.kind for c in choices}
    assert kinds["T3"] == CLIMB_AREA and kinds["S1"] == TURN_SPOT
    assert "T2" not in kinds and "S2" not in kinds  # outside the area
    assert [c.name for c in choices if c.kind == DEPTH] == [
        "TP near edge",
        "TP 1/4 deep",
        "TP 1/2 deep",
        "TP 3/4 deep",
        "TP far edge",
    ]
    by_name = {c.name: c for c in choices}
    assert by_name["T3"].within_m == 3000.0  # 15 km from the edge: the most, 3 km
    assert by_name["TP far edge"].within_m == 0.0  # on the edge: only flying through counts
    assert by_name["S1"].within_m == pytest.approx(3000.0, abs=50)  # 9 km from the edge: 3 km
    assert by_name["S1"].text == "fast pilots' turn spot S1 (7 flights)"
    assert by_name["T3"].rank < by_name["TP 1/2 deep"].rank


def _choice(name: str, km: float, rank: int, kind: str = CLIMB_AREA) -> TurnChoice:
    return TurnChoice(0, "TP", name, kind, _east(km), 5, 3000.0, rank)


def test_fit_prefers_flown_places_among_the_turns_on_target() -> None:
    task = _aat(Zone(CYLINDER, 15000.0))
    # 10 m/s; minimum time 30 min + 5 = 35 min: 21 km .. 30 km (window 15 min); the start and
    # finish are 5 km west, so a turn at x km east plans 2 * (x + 5) km
    choices = [[_choice("deep", 8.0, 3, DEPTH), _choice("T", 9.5, 1), _choice("far", 20.0, 0)]]
    fit = fit_to_time(task, choices, 10.0, 1800.0, AatSettings())
    assert [c[0].name for c in fit.combos] == ["T", "deep"] and fit.note == ""


def test_fit_says_when_the_task_ends_early_or_late() -> None:
    task = _aat(Zone(CYLINDER, 15000.0))
    short = fit_to_time(task, [[_choice("a", 1.0, 1)]], 10.0, 1800.0, AatSettings())
    assert short.note.startswith("task ends early at this speed: 15 min short")
    late = fit_to_time(task, [[_choice("a", 30.0, 1)]], 10.0, 1800.0, AatSettings())
    assert late.note.startswith("you finish late at this speed: 82 min over")
    gap = [[_choice("a", 5.0, 1), _choice("b", 20.0, 1)]]  # 20 km .. 50 km, window 21-30 km
    between = fit_to_time(task, gap, 10.0, 1800.0, AatSettings())
    assert between.combos[0][0].name == "b"
    assert between.note.startswith("no turns fit the time exactly: the plan is 48 min over")


def test_planned_distance_is_centre_to_turn_to_centre() -> None:
    task = _aat(Zone(CYLINDER, 15000.0))
    expected = 2 * distance_m(*_east(-5), *_east(40))
    assert planned_distance_m(task, [_choice("T3", 40.0, 1)]) == pytest.approx(expected)


# --- the plan (AC11-AC12) --------------------------------------------------------------------


def test_aat_turns_at_a_climb_area_and_its_heights_are_the_racing_planner_heights() -> None:
    task = _aat(Zone(CYLINDER, 15000.0))

    (option,) = _planner(task).options()

    assert option.aat is not None
    assert [c.name for c in option.aat.choices] == ["T3"]
    racing = Task("AAT day", (task.points[0], TaskPoint(TURN, "T3", *_east(40),
                                                        Zone(CYLINDER, 3000.0)),
                              task.points[-1]), False, None)  # fmt: skip
    plain = Planner(racing, _network(), FIELDS, ratio=RATIO, terrain=Flat(),  # type: ignore[arg-type]
                    safety=SAFETY)  # fmt: skip
    same = {r.leg.key: r.heights.commit_m_msl for r in plain.options()[0].legs}
    for result in option.legs:
        assert result.heights.commit_m_msl == same[result.leg.key]
    # oracle: T1 -> T2 is 20 km to field FB: 400 + 300 + 20000/30 + 30 = 1396.7 -> 1400 m
    t1 = next(r for r in option.legs if r.leg.start.name == "T1" and r.leg.end.name == "T2")
    assert t1.heights.commit_m_msl == 1400.0


def test_planned_row_says_when_to_be_at_the_turn() -> None:
    (option,) = _planner(_aat(Zone(CYLINDER, 15000.0))).options()
    assert option.aat is not None
    planned = next(r for r in option.aat.areas[0].rows if r.role == PLANNED)
    # 45 km from the start to T3 at 120 km/h = 22.5 min -> 0:23 (half up)
    assert planned.be_here_s == pytest.approx(45_000 / (120 / 3.6), rel=0.01)
    assert hm(planned.be_here_s or 0) == "0:23"


def test_nearer_and_farther_change_the_time_by_at_least_five_minutes() -> None:
    (option,) = _planner(_aat(Zone(CYLINDER, 15000.0))).options()
    assert option.aat is not None
    rows = {r.role: r for r in option.aat.areas[0].rows}
    assert set(rows) == {NEARER, PLANNED, FARTHER}
    assert rows[NEARER].delta_s <= -300 and rows[FARTHER].delta_s >= 300
    # the nearest such change: 1/4 deep (32.5 km, -15 km) and 3/4 deep (47.5 km, +15 km)
    assert rows[NEARER].choice.name == "TP 1/4 deep" and rows[FARTHER].choice.name == "TP 3/4 deep"
    assert rows[FARTHER].commit_m_msl is not None and rows[FARTHER].label in ("OK", "CAUTION")


def test_small_area_has_no_nearer_or_farther_turn() -> None:
    (option,) = _planner(_aat(Zone(CYLINDER, 2000.0), min_time_s=1200.0)).options()
    assert option.aat is not None
    assert [r.role for r in option.aat.areas[0].rows] == [PLANNED]


def test_a_faster_speed_plans_deeper_turns_never_other_heights() -> None:
    task = _aat(Zone(CYLINDER, 15000.0))
    slow = _planner(task, speed_kmh=100.0).options()[0]
    fast = _planner(task, speed_kmh=150.0).options()[0]
    assert slow.aat is not None and fast.aat is not None
    assert fast.aat.planned_m > slow.aat.planned_m
    for plan in (slow.aat, fast.aat):
        target = plan.min_time_s + AatSettings().target_extra_s
        assert target <= plan.planned_s <= target + AatSettings().window_s
    heights = {r.leg.key: r.heights.commit_m_msl for r in slow.legs}
    for result in fast.legs:  # the same leg has the same height whatever the speed
        if result.leg.key in heights:
            assert result.heights.commit_m_msl == heights[result.leg.key]


def test_an_aat_without_a_minimum_time_is_refused() -> None:
    task = _aat(Zone(CYLINDER, 15000.0))
    with pytest.raises(ValueError, match="minimum time"):
        _planner(Task(task.name, task.points, True, None))


def test_hm_rounds_half_up_and_signs_changes() -> None:
    assert hm(90) == "0:02" and hm(-90) == "-0:02" and hm(29) == "0:00"
    assert hm(3600 + 300, signed=True) == "+1:05" and hm(0, signed=True) == "0:00"


def test_a_route_near_the_edge_never_turns_outside_the_area() -> None:
    (area,) = areas_of(_aat(Zone(CYLINDER, 15000.0)))
    for choice in turn_choices(area, _network(), AatSettings()):
        # every point a route may pass to count as turning here lies inside the area
        assert choice.within_m <= area.room_m(choice.point) + 1e-6


def test_the_tip_of_a_sector_has_no_room() -> None:
    (area,) = areas_of(_aat(Zone(SECTOR, 15000.0, start_radial_deg=0.0, end_radial_deg=180.0)))
    assert area.room_m(_east(40)) == 0.0


def test_alternative_rows_are_planned_with_the_alternative_search() -> None:
    from comp_prep.task.planner import ALTERNATIVE, FAST, SAFEST

    planner = _planner(_aat(Zone(CYLINDER, 15000.0)))
    (option,) = planner.options()
    assert option.aat is not None
    inner = planner.planner(option.aat.choices)
    leg = option.legs[1].leg  # on the fast way: the alternative search makes it dearer
    base = inner.base_cost(leg)
    assert planner._cost_for(FAST, inner)(leg) == base
    assert planner._cost_for(ALTERNATIVE, inner)(leg) == pytest.approx(
        base * inner.settings.alternative_factor
    )
    assert planner._cost_for(SAFEST, inner)(leg) == inner.safe_cost(leg)


# --- several areas, thinning, fallback (review of step 2a) -----------------------------------


def _two_areas(min_time_s: float = 1800.0) -> Task:
    return Task(
        "AAT day",
        (
            TaskPoint(START, "S", *_east(-5), Zone(LINE, 5000.0)),
            TaskPoint(TURN, "A1", *_east(20), Zone(CYLINDER, 3000.0)),
            TaskPoint(TURN, "A2", *_east(40), Zone(CYLINDER, 3000.0)),
            TaskPoint(FINISH, "F", *_east(-5), Zone(CYLINDER, 3000.0)),
        ),
        True,
        min_time_s,
    )


def test_distance_table_adds_the_legs_through_every_area() -> None:
    from comp_prep.task.aat import _distance_table

    task = _two_areas()
    a = [[_choice("a5", 5.0, 1), _choice("a10", 10.0, 1)]]
    b = [_choice("b20", 20.0, 1), _choice("b30", 30.0, 1)]
    c = [_choice("c15", 15.0, 1)]
    combos, dist = _distance_table(task, [a[0], b, c])
    # hand sums along the line (start/finish 5 km west): 10 -> 30 -> 15 -> finish
    # = 15 + 20 + 15 + 20 = 70 km; 5 -> 20 -> 15 -> finish = 10 + 15 + 5 + 20 = 50 km
    by_combo = {tuple(int(i) for i in row): d for row, d in zip(combos, dist, strict=True)}
    assert len(by_combo) == 4
    assert by_combo[(1, 1, 0)] == pytest.approx(70_000, abs=5)
    assert by_combo[(0, 0, 0)] == pytest.approx(50_000, abs=5)


def test_two_areas_turn_at_their_climb_areas_with_a_be_here_time_for_each() -> None:
    (option,) = _planner(_two_areas()).options()
    assert option.aat is not None
    assert [c.name for c in option.aat.choices] == ["T2", "T3"]
    # 25 + 20 + 45 = 90 km; at 120 km/h: be at T2 after 25 km (0:13), at T3 after 45 km (0:23)
    assert option.aat.planned_m == pytest.approx(90_000, abs=50)
    planned = [next(r for r in a.rows if r.role == PLANNED) for a in option.aat.areas]
    assert [hm(r.be_here_s or 0) for r in planned] == ["0:13", "0:23"]
    assert [a.area.name for a in option.aat.areas] == ["A1", "A2"]


def test_thinning_keeps_depth_points_and_the_busiest_places() -> None:
    from comp_prep.task.aat import _thin

    def area(k: int) -> list[TurnChoice]:
        known = [TurnChoice(k, "A", f"T{k}{i}", CLIMB_AREA, _east(i), 10 + i, 3000.0, 1)
                 for i in range(5)]  # fmt: skip
        depth = [TurnChoice(k, "A", f"D{k}{i}", DEPTH, _east(i), 0, 0.0, 3) for i in range(5)]
        return known + depth

    lists = _thin([area(0), area(1), area(2)], 300)

    assert math.prod(len(c) for c in lists) <= 300
    for choices in lists:
        assert sum(c.kind == DEPTH for c in choices) == 5  # every depth point kept
        known = [c.flights for c in choices if c.kind == CLIMB_AREA]
        assert known == sorted(known) and (not known or known[-1] == 14)  # busiest kept


def test_when_the_best_turns_cannot_be_reached_the_next_best_are_used_and_said(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from comp_prep.task.aat import UNREACHED

    real = Planner.search

    def search(self: Planner, cost):  # type: ignore[no-untyped-def]
        if any(tp.name == "T3" for tp in self.task.turnpoints):
            return None  # the climb area cannot be reached in this test
        return real(self, cost)

    monkeypatch.setattr(Planner, "search", search)
    planner = AatPlanner(
        _aat(Zone(CYLINDER, 15000.0)),
        _network(),
        FIELDS,
        speed_kmh=120.0,
        speed_note="test",
        ratio=RATIO,
        terrain=Flat(),  # type: ignore[arg-type]
        safety=SAFETY,
        aat=AatSettings(max_combos=1),
    )  # only T3 planned first
    (option,) = planner.options()
    assert option.aat is not None
    assert option.aat.choices[0].name != "T3"
    assert option.aat.note.startswith(UNREACHED)


def test_no_options_when_no_turns_can_be_reached(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(Planner, "search", lambda self, cost: None)
    assert _planner(_aat(Zone(CYLINDER, 15000.0))).options() == []
