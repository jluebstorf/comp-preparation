"""Spec 006 AC2-AC6: route options around a racing task, safety labels, critical points.

Synthetic network on flat ground (400 m), glide ratio 30 (as in the spec 005 oracle tests).
Assumptions from ``sections/assumptions.toml``: arrival 300 m, 150 m above terrain, GPS margin
30 m. Hand-checked: a glide of L km to a field at 400 m needs 400 + 300 + L * 1000 / 30 + 30 m.
"""

from __future__ import annotations

import dataclasses
import itertools
import json
from pathlib import Path

import numpy as np
import pytest

from comp_prep.cards.settings import read_settings as read_safety_settings
from comp_prep.geo.geometry import destination, distance_m
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable
from comp_prep.routes.network_file import (
    FORMAT,
    NetArea,
    NetDanger,
    NetRoute,
    Network,
    NetworkFileError,
    read_network,
)
from comp_prep.task.critical import (
    COMMIT,
    FEW_FIELDS,
    FINAL,
    NO_WAY_BACK,
    PNR,
    TRAP,
    CriticalPoint,
    critical_points,
)
from comp_prep.task.model import CYLINDER, FINISH, LINE, START, TURN, Task, TaskPoint, Zone
from comp_prep.task.planner import (
    ALTERNATIVE,
    CAUTION,
    FAST,
    LABEL_RANK,
    NO_ROUTE_DATA,
    OK,
    SAFEST,
    UNSAFE,
    Leg,
    Node,
    Option,
    Planner,
    PlanSettings,
    where,
)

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


def _field(name: str, at: tuple[float, float], **kw: object) -> SafeLandable:
    values: dict[str, object] = {
        "name": name, "code": name, "kind": "outlanding field", "lat_deg": at[0],
        "lon_deg": at[1], "elevation_m": 400.0, "terrain_m": 400.0, "runway_dir_deg": None,
        "runway_length_m": None, "warnings": [], "source": "organisers", "basis": CHECKED_BY_PO,
        "colour": None, "emergency_only": False, "rating_note": "",
    }  # fmt: skip
    values.update(kw)
    return SafeLandable(**values)  # type: ignore[arg-type]


def _area(name: str, at: tuple[float, float], median: float | None = 3000.0,
          p90: float | None = 3500.0) -> NetArea:  # fmt: skip
    return NetArea(name, at[0], at[1], 20, median, p90, 30)


def _route(name: str, a: NetArea, b: NetArea, *, flights: int = 10, fast: int = 5,
           reasons: tuple[str, ...] = (), bend_km: float = 0.0) -> NetRoute:  # fmt: skip
    mid = ((a.lat_deg + b.lat_deg) / 2, (a.lon_deg + b.lon_deg) / 2)
    if bend_km:
        mid = destination(*mid, 0.0, bend_km * 1000)
    path = ((a.lat_deg, a.lon_deg), mid, (b.lat_deg, b.lon_deg))
    return NetRoute(name, a.name, b.name, path, flights, 4, fast, 1.0, reasons, 1500.0, fast)


def _task(tp_at: tuple[float, float], radius_m: float = 3000.0) -> Task:
    start, finish = _east(-5), _east(-5)
    return Task(
        "Test day",
        (
            TaskPoint(START, "S", *start, Zone(LINE, 5000.0)),
            TaskPoint(TURN, "TP", *tp_at, Zone(CYLINDER, radius_m)),
            TaskPoint(FINISH, "F", *finish, Zone(CYLINDER, 3000.0)),
        ),
        False,
        None,
    )


def _planner(task: Task, network: Network, fields: list[SafeLandable],
             **settings: object) -> Planner:  # fmt: skip
    return Planner(task, network, fields, ratio=RATIO, terrain=Flat(),  # type: ignore[arg-type]
                   safety=SAFETY, settings=PlanSettings(**settings))  # type: ignore[arg-type]  # fmt: skip


A, B, C = _area("T1", _east(0)), _area("T2", _east(32)), _area("T3", _east(60))
FIELDS = [_field("FA", _east(0)), _field("FB", _east(32)), _field("FC", _east(60)),
          _field("FS", _east(-5))]  # fmt: skip


def _line_network(**route_kw: object) -> Network:
    routes = [_route("R1", A, B), _route("R2", B, C), _route("R3", C, B), _route("R4", B, A)]
    return Network({a.name: a for a in (A, B, C)}, routes, [NetDanger("outlanding", *_east(30),
                                                                         3)])  # fmt: skip


# --- options -------------------------------------------------------------------------------------


def test_option_follows_known_routes_and_reaches_the_turnpoint_on_a_route() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)

    options = planner.options()

    first = options[0]
    names = [where(r.leg) for r in first.legs]
    assert names == [
        "start S -> T1 (no route data)", "T1 -> T2 (R1)", "T2 -> T3 (R2)", "T3 -> T2 (R3)",
        "T2 -> T1 (R4)", "T1 -> finish F (no route data)",
    ]  # fmt: skip
    assert first.legs[2].leg.reaches == (0,)  # R2 ends in the turnpoint's cylinder
    assert first.legs[-1].leg.final
    assert first.role.startswith(FAST)


def test_commit_height_on_a_known_route_is_the_safety_engine_number() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    option = planner.options()[0]
    r1 = option.legs[1]
    # Hand-checked: route R1 is 32 km to FB at 400 m: 400 + 300 + 32000 / 30 + 30 = 1796.7 m,
    # rounded up to 1800 m.
    assert r1.heights.commit_m_msl == pytest.approx(1800.0)
    assert r1.heights.commit_field is not None and r1.heights.commit_field.name == "FB"
    assert r1.label == OK


def test_turnpoint_off_every_route_is_flown_through_its_centre_with_no_route_data() -> None:
    tp = _east(45, north_km=20)
    planner = _planner(_task(tp, radius_m=500.0), _line_network(), FIELDS)

    option = planner.options()[0]

    turns = [r for r in option.legs if r.leg.via]
    assert len(turns) == 1 and turns[0].leg.via == "TP"
    assert tp in turns[0].leg.path
    assert turns[0].label == CAUTION and NO_ROUTE_DATA in turns[0].reasons
    assert "via TP" in where(turns[0].leg)


def test_no_option_when_a_turnpoint_is_beyond_every_gap() -> None:
    planner = _planner(_task(_east(300)), _line_network(), FIELDS)
    assert planner.options() == []


def test_fast_unsafe_option_is_shown_with_the_safest_beside_it() -> None:
    d = _area("T4", _east(32, north_km=25))
    routes = [
        _route(
            "R1", A, B, fast=10, reasons=("4 of 10 pilots landed out within 20 km after the end",)
        ),
        _route("R2", B, C, fast=10),
        _route("R5", A, d, fast=1),
        _route("R6", d, C, fast=1),
        _route("R3", C, A, fast=10, bend_km=-25),
    ]
    network = Network({a.name: a for a in (A, B, C, d)}, routes, [])
    planner = _planner(_task(_east(60)), network, [*FIELDS, _field("FD", _east(32, 25))],
                       max_gap_km=20.0)  # fmt: skip

    options = planner.options()

    by_role = {o.role: o for o in options}
    assert by_role[FAST].label == UNSAFE
    assert any("trap" in reason for _, reason in by_role[FAST].reasons)
    assert by_role[SAFEST].label != UNSAFE
    assert "T1 -> T4 (R5)" in [where(r.leg) for r in by_role[SAFEST].legs]
    assert len(options) <= 3


def test_safest_equal_to_fast_is_said_on_the_one_option() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    options = planner.options()
    assert options[0].also_safest
    assert options[0].title == f"{FAST}; also the {SAFEST} way found"
    assert all(o.role != SAFEST for o in options)


def test_alternative_differs_from_the_first_option_or_is_dropped() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    options = planner.options()
    for a, b in itertools.pairwise(options):
        assert not planner.same(a, b)
    assert all(o.role != ALTERNATIVE or o.legs for o in options)


# --- labels (AC5) --------------------------------------------------------------------------------


def _leg(route: NetRoute | None, a: NetArea = A, b: NetArea = B) -> Leg:
    start = Node("area", a.name, a.lat_deg, a.lon_deg)
    end = Node("area", b.name, b.lat_deg, b.lon_deg)
    path = route.path if route else ((a.lat_deg, a.lon_deg), (b.lat_deg, b.lon_deg))
    return Leg(start, end, path, route, ())


def _label(route: NetRoute | None, area: NetArea = A,
           fields: list[SafeLandable] | None = None) -> tuple[str, tuple[str, ...]]:  # fmt: skip
    network = Network({area.name: area, B.name: B}, [], [])
    planner = _planner(_task(_east(60)), network, FIELDS if fields is None else fields)
    result = planner.result(_leg(route, area))
    return result.label, result.reasons


def test_known_route_with_checked_field_below_the_median_top_is_ok() -> None:
    assert _label(_route("R1", A, B)) == (OK, ())


def test_commit_above_the_median_climb_top_is_caution() -> None:
    label, reasons = _label(_route("R1", A, B), _area("T1", _east(0), median=1790, p90=1800))
    assert label == CAUTION  # 1800 m is not above the 90th percentile 1800 m
    assert "above the median climb top in T1 (1790 m)" in reasons[0]


def test_commit_above_the_90th_percentile_climb_top_is_unsafe() -> None:
    label, reasons = _label(_route("R1", A, B), _area("T1", _east(0), median=1500, p90=1790))
    assert label == UNSAFE
    assert "only 1 climb in 10 gets that high" in reasons[0]


def test_too_few_tops_for_a_90th_percentile_is_said() -> None:
    label, reasons = _label(_route("R1", A, B), _area("T1", _east(0), median=1700, p90=None))
    assert label == CAUTION
    assert any("too few climbs in T1" in r for r in reasons)


def test_unknown_climb_tops_are_caution() -> None:
    label, reasons = _label(_route("R1", A, B), _area("T1", _east(0), median=None, p90=None))
    assert label == CAUTION and "climb tops in T1 unknown" in reasons[0]


def test_trap_is_unsafe() -> None:
    label, reasons = _label(_route("R1", A, B, reasons=("3 of 10 pilots landed out",)))
    assert label == UNSAFE and reasons[0] == "trap: 3 of 10 pilots landed out"


def test_no_reachable_field_is_unsafe() -> None:
    label, reasons = _label(_route("R1", A, B), fields=[_field("FAR", _east(300))])
    assert label == UNSAFE and reasons[0].startswith("no usable field reachable")


def test_field_not_checked_by_the_po_is_caution() -> None:
    rated = "rated by streckenflug.at 2021 (Kat A), not checked by you"
    label, reasons = _label(_route("R1", A, B), fields=[_field("FB", _east(32), basis=rated)])
    assert label == CAUTION and "commit field FB not checked by you" in reasons[0]


def test_gap_without_route_data_is_at_least_caution() -> None:
    label, reasons = _label(None)
    assert label == CAUTION and reasons == (NO_ROUTE_DATA,)


def test_route_with_few_flights_is_caution() -> None:
    label, reasons = _label(_route("R1", A, B, flights=4))
    assert label == CAUTION and "only 4 flights" in reasons[0]


def test_unknown_terrain_is_caution() -> None:
    class Unknown(Flat):
        def heights_m(
            self, lats: np.ndarray, lons: np.ndarray, *, highest_corner: bool = False
        ) -> np.ndarray:
            out = np.full(np.shape(lats), 400.0)
            return np.where(lats > 42.503, np.nan, out)

    network = Network({A.name: A, B.name: B}, [], [])
    fields = [FIELDS[0], FIELDS[2], _field("NORTH", _east(32, 0.8))]  # NORTH: nearest the end
    planner = Planner(_task(_east(60)), network, fields,
                      ratio=RATIO, terrain=Unknown(), safety=SAFETY)  # type: ignore[arg-type]  # fmt: skip
    result = planner.result(_leg(_route("R1", A, B)))
    assert result.label == CAUTION
    assert any("terrain unknown" in r for r in result.reasons)


def test_option_label_is_the_worst_leg() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    ok = planner.result(_leg(_route("R1", A, B)))
    gap = planner.result(_leg(None))
    assert Option("x", [ok]).label == OK
    assert Option("x", [ok, gap]).label == CAUTION
    assert Option("x", []).label == OK


# --- few fields and critical points (AC6) --------------------------------------------------------


def test_few_fields_stretch_is_where_the_nearest_field_is_beyond_the_limit() -> None:
    planner = _planner(_task(_east(60)), _line_network(), [_field("FA", _east(0))],
                       few_fields_km=20.0)  # fmt: skip
    stretches = planner.few_fields([_east(0), _east(60)])
    assert len(stretches) == 1
    assert stretches[0].from_km == pytest.approx(21, abs=1.01)
    assert stretches[0].to_km == pytest.approx(60, abs=1.01)
    assert stretches[0].nearest_km == pytest.approx(60, abs=1.01)
    assert planner.few_fields([_east(0), _east(10)]) == []


def test_few_fields_stretch_that_ends_before_the_path_ends() -> None:
    planner = _planner(_task(_east(60)), _line_network(),
                       [_field("FA", _east(0)), _field("FC", _east(60))])  # fmt: skip
    stretches = planner.few_fields([_east(0), _east(60)])
    assert len(stretches) == 1 and stretches[0].to_km < 40


def test_critical_points_in_flying_order_with_final_glide() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    option = planner.options()[0]

    points = critical_points(option)

    kinds = [p.kind for p in points]
    assert kinds.count(COMMIT) == len(option.legs) - 1
    assert kinds[-1] in (FINAL, PNR) and FINAL in kinds
    alongs = [p.along_km for p in points]
    assert alongs == sorted(alongs)
    r1 = next(p for p in points if p.where == "T1" and p.kind == COMMIT and "T2" in p.what)
    assert r1.height_text == "1800 m"
    assert "route R1, 10 pilots on 4 days" in r1.note
    assert "fast pilots left at 1500 m (5 flights)" in r1.note
    final = next(p for p in points if p.kind == FINAL)
    assert final.what.startswith("final glide") and "computed, no flights" in final.note


def test_critical_points_show_trap_no_field_point_of_no_return_and_few_fields() -> None:
    trap = _route("R1", A, B, reasons=("3 of 10 pilots landed out",))
    network = Network({a.name: a for a in (A, B, C)}, [trap], [])
    far_task = _task(_east(60))
    planner = _planner(far_task, network, [_field("FA", _east(0)), _field("FS", _east(-5))])
    leg_ab = planner.result(_leg(trap))
    leg_bc = planner.result(_leg(None, B, C))
    option = Option(FAST, [leg_ab, leg_bc], planner.few_fields([_east(0), _east(60)]))

    kinds = [p.kind for p in critical_points(option)]

    assert TRAP in kinds and FEW_FIELDS in kinds
    assert COMMIT in kinds
    assert option.reasons and option.known_share == pytest.approx(32 / 60, abs=0.01)
    assert option.fast_flights == 5


def test_point_of_no_return_appears_when_the_start_field_goes_out_of_reach() -> None:
    planner = _planner(_task(_east(60)), _line_network(),
                       [_field("FA", _east(0)), _field("FC", _east(60))])  # fmt: skip
    result = planner.result(_leg(None, A, C))
    points = critical_points(Option(FAST, [result]))
    pnr = [p for p in points if p.kind == PNR]
    assert len(pnr) == 1 and "back to FA" in pnr[0].what
    # Hand-checked: commit 400+300+60000/30+30 = 2730 m; back to FA from x km out needs
    # 730 + x*1000/30 and the glider has 2730 - x*1000/30 left: equal at x = 30 km.
    assert pnr[0].along_km == pytest.approx(30, abs=0.6)


# --- network file --------------------------------------------------------------------------------


def _network_json(**changes: object) -> dict[str, object]:
    data: dict[str, object] = {
        "format": FORMAT,
        "areas": [{"name": "T1", "lat": 42.5, "lon": 13.0, "flights": 9,
                   "median_top_m_msl": 2500.0, "p90_top_m_msl": None, "tops_known": 5},
                  {"name": "T2", "lat": 42.5, "lon": 13.3, "flights": 9,
                   "median_top_m_msl": None, "p90_top_m_msl": None, "tops_known": 0}],
        "routes": [{"name": "R1", "start": "T1", "end": "T2", "path": [[42.5, 13.0],
                    [42.5, 13.3]], "flights": 6, "days": 3, "fast_flights": 2,
                    "reached_share": 0.9, "landed_out_reasons": [], "fast_start_m_msl": None,
                    "fast_start_flights": 2}],
        "danger": [{"kind": "outlanding", "lat": 42.6, "lon": 13.1, "events": 3}],
        "aat_speed_kmh": 120.0, "aat_speed_days": 10,
        "turn_spots": [],
    }  # fmt: skip
    data.update(changes)
    return data


def test_network_file_is_read_back(tmp_path: Path) -> None:
    path = tmp_path / "network.json"
    path.write_text(json.dumps(_network_json()), encoding="utf-8")
    network = read_network(path)
    assert network.areas["T1"].median_top_m_msl == 2500.0
    assert network.areas["T1"].p90_top_m_msl is None
    assert network.routes[0].path[1] == (42.5, 13.3)
    assert network.danger[0].events == 3


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "does not exist"),
        ("{", "is damaged"),
        (json.dumps(_network_json(format="comp-prep network 1")), "another version"),
        (json.dumps(_network_json(areas=[{"name": "T1"}])), "is damaged"),
        (json.dumps(_network_json(areas=[])), "is damaged \\(route R1\\)"),
        (json.dumps(_network_json(danger=[{"kind": "x", "lat": "n", "lon": 1, "events": 1}])),
         "is damaged"),
    ],
)  # fmt: skip
def test_damaged_network_file_says_to_run_routes_again(
    tmp_path: Path, content: str | None, message: str
) -> None:
    path = tmp_path / "network.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    with pytest.raises(NetworkFileError, match=message):
        read_network(path)


def test_network_file_number_fields_refuse_text(tmp_path: Path) -> None:
    data = _network_json()
    areas = data["areas"]
    assert isinstance(areas, list)
    areas[0] = {**areas[0], "median_top_m_msl": "high"}
    path = tmp_path / "network.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(NetworkFileError, match="is damaged"):
        read_network(path)


def test_plan_settings_defaults_match_the_spec() -> None:
    settings = PlanSettings()
    assert settings.few_fields_km == 20.0  # PO, 2026-12-01
    assert settings.max_options == 3
    assert dataclasses.replace(settings, max_options=1).max_options == 1
    assert distance_m(*_east(0), *_east(30)) == pytest.approx(30_000, rel=1e-3)


def test_quick_label_matches_the_full_label_and_is_cached() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    trap = _leg(_route("R1", A, B, reasons=("3 of 10 pilots landed out",)))
    gap = _leg(None, A, C)
    assert planner.label(trap) == UNSAFE
    assert planner.label(gap) == planner.result(gap).label == CAUTION
    full_first = _leg(_route("R9", A, B))
    assert planner.result(full_first).label == planner.label(full_first) == OK


# --- review round 1 fixes -------------------------------------------------------------------------


def test_nearly_the_same_but_safer_way_is_kept_as_its_own_option() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    ok = planner.result(_leg(_route("R1", A, B)))
    trap = planner.result(_leg(_route("R8", A, B, reasons=("3 of 10 pilots landed out",))))
    fast = Option(FAST, [trap])
    safest = Option(SAFEST, [ok])
    assert planner.same(fast, safest)  # same path, different labels

    kept: list[Option] = []
    for option in (fast, safest):  # the same rule as Planner.options
        twin = next((o for o in kept if planner.same(option, o)), None)
        if twin is None or (option.role == SAFEST and LABEL_RANK[option.label] <
                            LABEL_RANK[twin.label]):  # fmt: skip
            kept.append(option)
    assert [o.role for o in kept] == [FAST, SAFEST]


def test_options_keep_a_safer_twin() -> None:
    """End to end: the fast way has a trap on R1; the safest way avoids it by a short detour
    through T4 (2 km off the line), so both paths overlap by more than 80 %."""
    d = _area("T4", _east(16, north_km=2))
    routes = [
        _route("R1", A, B, fast=10, reasons=("4 of 10 pilots landed out",)),
        _route("R2", B, C, fast=10), _route("R3", C, B, fast=10), _route("R4", B, A, fast=10),
        _route("R5", A, d, fast=1), _route("R6", d, B, fast=1),
    ]  # fmt: skip
    network = Network({a.name: a for a in (A, B, C, d)}, routes, [])
    planner = _planner(_task(_east(60)), network, [*FIELDS, _field("FD", _east(16, 2))],
                       max_gap_km=10.0)  # fmt: skip

    options = planner.options()

    labels = {o.role: o.label for o in options}
    assert labels[FAST] == UNSAFE
    assert SAFEST in labels and labels[SAFEST] != UNSAFE
    assert not any(o.also_safest for o in options)


def _final_leg(planner: Planner) -> Leg:
    start = Node("area", A.name, A.lat_deg, A.lon_deg)
    return Leg(start, planner.finish, (start.point, planner.finish.point), None, (), final=True)


def test_final_glide_height_without_a_finish_minimum_is_the_engine_number() -> None:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    result = planner.result(_final_leg(planner))
    # Hand-checked: 5 km from T1 to the finish field FS at 400 m:
    # 400 + 300 + 5000 / 30 + 30 = 896.7 m, rounded up to 900 m.
    assert result.heights.commit_m_msl == pytest.approx(900.0)
    assert planner.finish_note == "no minimum finish height in the task file"


def test_minimum_finish_height_raises_the_final_glide() -> None:
    task = dataclasses.replace(_task(_east(60)), finish_min_m=1500.0)
    planner = _planner(task, _line_network(), FIELDS)
    result = planner.result(_final_leg(planner))
    # Hand-checked: 1500 + 5000 / 30 + 30 = 1696.7 m, rounded up to 1700 m.
    assert result.heights.commit_m_msl == pytest.approx(1700.0)
    assert result.heights.limited_by == "finish height"
    assert planner.label(_final_leg(planner)) == result.label
    points = critical_points(Option(FAST, [result], finish_note=planner.finish_note))
    final = next(p for p in points if p.kind == FINAL)
    assert "set by the minimum finish height" in final.note
    assert "minimum finish height 1500 m MSL" in final.note


def test_minimum_finish_height_above_ground_uses_the_terrain_at_the_finish() -> None:
    task = dataclasses.replace(_task(_east(60)), finish_min_m=1000.0,
                               finish_min_above_ground=True)  # fmt: skip
    planner = _planner(task, _line_network(), FIELDS)
    assert planner.finish_min_m_msl == pytest.approx(1400.0)  # 400 m ground + 1000 m
    assert "1000 m above ground = 1400 m MSL" in planner.finish_note


def test_minimum_finish_height_above_unknown_ground_is_said_not_guessed() -> None:
    class Unknown(Flat):
        def heights_m(
            self, lats: np.ndarray, lons: np.ndarray, *, highest_corner: bool = False
        ) -> np.ndarray:
            return np.full(np.shape(lats), np.nan)

    task = dataclasses.replace(_task(_east(60)), finish_min_m=1000.0,
                               finish_min_above_ground=True)  # fmt: skip
    planner = Planner(task, _line_network(), FIELDS, ratio=RATIO, terrain=Unknown(),  # type: ignore[arg-type]
                      safety=SAFETY)  # fmt: skip
    assert planner.finish_min_m_msl is None
    assert "NOT included: terrain at the finish unknown" in planner.finish_note
    final = planner.result(_final_leg(planner))
    assert final.label != OK
    assert any("NOT included" in r for r in final.reasons)


def test_way_back_open_the_whole_way_is_said_on_the_commit_line() -> None:
    planner = _planner(_task(_east(60)), _line_network(), [FIELDS[1]])  # only FB, at the end
    points = critical_points(Option(FAST, [planner.result(_leg(_route("R1", A, B)))]))
    commit = next(p for p in points if p.kind == COMMIT)
    assert "way back to FB open the whole way" in commit.note
    assert not [p for p in points if p.kind in (PNR, NO_WAY_BACK)]


def _with_heights(**changes: object) -> list[CriticalPoint]:
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)
    base = planner.result(_leg(_route("R1", A, B)))
    heights = dataclasses.replace(base.heights, **changes)  # type: ignore[arg-type]
    return critical_points(Option(FAST, [dataclasses.replace(base, heights=heights)]))


def test_no_field_near_the_start_in_reach_is_no_way_back() -> None:
    points = _with_heights(start_field=None, pnr_whole_way=False, pnr_point=None,
                           pnr_along_m=None)  # fmt: skip
    assert any(p.kind == NO_WAY_BACK and "no usable field near T1" in p.what
               for p in points)  # fmt: skip


def test_start_field_out_of_reach_at_the_commit_height_is_no_way_back() -> None:
    points = _with_heights(pnr_whole_way=False, pnr_point=None, pnr_along_m=None)
    assert any(p.kind == NO_WAY_BACK and "out of reach at the commit height" in p.what
               for p in points)  # fmt: skip


def test_network_file_refuses_nan_and_a_list(tmp_path: Path) -> None:
    path = tmp_path / "network.json"
    path.write_text("[1]", encoding="utf-8")
    with pytest.raises(NetworkFileError, match="another version"):
        read_network(path)
    data = _network_json()
    text = json.dumps(data).replace('"median_top_m_msl": 2500.0', '"median_top_m_msl": NaN')
    path.write_text(text, encoding="utf-8")
    with pytest.raises(NetworkFileError, match="is damaged"):
        read_network(path)


def test_option_on_known_routes_with_checked_fields_is_ok() -> None:
    """PO, 2026-12-01: the straight leg from the start line and the straight final glide have no
    route data by nature; that alone is no reason for CAUTION."""
    planner = _planner(_task(_east(60)), _line_network(), FIELDS)

    option = planner.options()[0]

    assert option.legs[0].leg.start.kind == "start" and option.legs[-1].leg.final
    assert [r.label for r in option.legs] == [OK] * len(option.legs)
    assert option.label == OK


def test_final_glide_through_a_turnpoint_without_route_data_stays_caution() -> None:
    planner = _planner(_task(_east(45, north_km=20), radius_m=500.0), _line_network(), FIELDS)
    start = Node("area", A.name, A.lat_deg, A.lon_deg)
    tp = planner.task.turnpoints[0]
    leg = Leg(start, planner.finish, (start.point, (tp.lat_deg, tp.lon_deg), planner.finish.point),
              None, (0,), final=True, via=tp.name)  # fmt: skip
    assert NO_ROUTE_DATA in planner.result(leg).reasons
