"""Route options around a racing task, their safety labels and critical points (spec 006, AC2-AC6).

Safety-critical. Every height comes from the spec 004/005 engine (``route_heights``) with the
fields usable now (``landables_for_safety``, ADR-0008/0010); nothing here invents a margin.

**Graph.** Nodes are the start, the climb areas of spec 005 and the finish. A search state is a
node plus how many turnpoints have been reached. Legs:

- a known route A -> B (spec 005); it reaches the next turnpoint(s) if its typical path enters
  their cylinder;
- a gap A -> B, straight, between areas at most ``max_gap_km`` apart, with no route data: a
  computed height, "computed, no flights" (ADR-0013); it also reaches cylinders it crosses;
- a turn A -> turnpoint -> B through the turnpoint itself (any zone shape; for a cylinder that
  is conservative: longer than needed), with no route data;
- from the start: a gap or a turn to an area; to the finish: a gap from an area (or a turn
  through the last turnpoint) once every turnpoint is reached. The leg into the finish is the
  final glide.

**Options.** Dijkstra on leg costs (length in km, x ``gap_factor`` for legs without route data):
- *most flown by fast pilots*: a route's cost is lowered by up to ``popularity_bonus`` for its
  share of fast flights (most used = cheapest); safety is ignored, so an unsafe route can win
  (PO, 2026-12-01: show it, labelled);
- *safest*: UNSAFE legs cost ``unsafe_factor`` more, CAUTION legs ``caution_factor`` more; every
  leg the search looks at is labelled from its commit height (the point of no return is worked
  out only for the legs shown);
- *alternative*: as the first, with the first option's legs ``alternative_factor`` dearer.
Options whose paths overlap by more than ``same_share`` count as one. At most three are shown.

**Labels** (AC5, worst part wins; PO 2026-12-01, option B): UNSAFE = no usable field reachable,
trap warning, or a commit height above the start area's 90th percentile climb top (only 1 climb
in 10 gets that high); CAUTION = above the median climb top, no route data (except the straight
leg from the start line and the straight final glide, PO 2026-12-01), a field not checked by the
PO, fewer than 5 flights, climb tops unknown, terrain unknown; else OK.
"""

from __future__ import annotations

import dataclasses
import heapq
import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import numpy as np

from comp_prep.cards.safe_height import round_up_10
from comp_prep.cards.settings import Settings as SafetySettings
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import CHECKED_BY_PO, SafeLandable
from comp_prep.geo.terrain import Terrain
from comp_prep.routes.commit import RouteHeights, densify, route_heights
from comp_prep.routes.network import distance_to_path_m
from comp_prep.routes.network_file import NetArea, NetRoute, Network
from comp_prep.task.model import CYLINDER, Task, TaskPoint

if TYPE_CHECKING:
    from comp_prep.task.aat import AatPlan

Point = tuple[float, float]
LegKey = tuple[str, str, str, tuple[Point, ...]]

OK = "OK"
CAUTION = "CAUTION"
UNSAFE = "UNSAFE"
LABEL_RANK = {OK: 0, CAUTION: 1, UNSAFE: 2}

FAST = "most flown by fast pilots"
SAFEST = "safest"
ALTERNATIVE = "alternative"

NO_ROUTE_DATA = "no route data: height computed, no flights"
NOT_CHECKED = "commit field {name} not checked by you ({basis})"
FEW_FLIGHTS = "only {n} flights behind this route"
TOPS_UNKNOWN = "climb tops in {area} unknown: cannot tell whether the commit height is reachable"
ABOVE_MEDIAN = (
    "commit height {commit:.0f} m is above the median climb top in {area} ({top:.0f} m): "
    "you need a better than average climb"
)
ABOVE_P90 = (
    "commit height {commit:.0f} m is above the 90th percentile climb top in {area} "
    "({top:.0f} m): only 1 climb in 10 gets that high"
)
P90_UNKNOWN = "too few climbs in {area} ({n}) to tell how rarely a climb gets that high"
TERRAIN_UNKNOWN = "terrain unknown on the way to some fields (run comp-prep geo)"
MIN_ROUTE_FLIGHTS = 5
FINISH_HEIGHT = "finish height"


@dataclass(frozen=True)
class PlanSettings:
    max_gap_km: float = 50.0
    gap_factor: float = 1.5
    popularity_bonus: float = 0.3
    unsafe_factor: float = 5.0
    caution_factor: float = 1.3
    alternative_factor: float = 1.5
    same_share: float = 0.8
    same_within_m: float = 3000.0
    few_fields_km: float = 20.0
    near_fields_km: float = 3.0
    max_options: int = 3


@dataclass(frozen=True)
class Node:
    kind: str  # "start", "area", "finish"
    name: str
    lat_deg: float
    lon_deg: float

    @property
    def point(self) -> Point:
        return (self.lat_deg, self.lon_deg)


@dataclass(frozen=True)
class Leg:
    start: Node
    end: Node
    path: tuple[Point, ...]
    route: NetRoute | None  # None: no route data (gap or turn)
    reaches: tuple[int, ...]  # turnpoint indexes (0-based among the turnpoints) reached on it
    final: bool = False  # into the finish
    via: str = ""  # turn legs: the turnpoint flown to on the way

    @property
    def key(self) -> LegKey:
        return (self.start.name, self.end.name, self.route.name if self.route else "", self.path)

    @property
    def length_m(self) -> float:
        return sum(distance_m(*a, *b) for a, b in itertools.pairwise(self.path))


@dataclass(frozen=True)
class LegResult:
    leg: Leg
    heights: RouteHeights
    label: str
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class Stretch:
    """A part of the way where the nearest usable field is far away."""

    from_km: float
    to_km: float
    nearest_km: float


@dataclass
class LegCache:
    """Heights and labels of legs already worked out, shared by planners of one task sheet (an
    AAT tries many turn combinations whose legs are mostly the same). A leg's heights and label
    depend only on its path, ends and whether it is the final glide, never on the turnpoints."""

    results: dict[tuple[LegKey, bool], tuple[RouteHeights, str, tuple[str, ...]]] = field(
        default_factory=dict
    )
    labels: dict[tuple[LegKey, bool], str] = field(default_factory=dict)


@dataclass
class Option:
    role: str
    legs: list[LegResult]
    few_fields: list[Stretch] = field(default_factory=list)
    few_fields_km: float = 20.0
    also_safest: bool = False  # the safest search found this same way (no safer one exists)
    finish_note: str = ""  # how the final glide treats the minimum finish height
    aat: AatPlan | None = None  # assigned area task: the turns and times (spec 006 step 2)

    @property
    def title(self) -> str:
        return f"{self.role}; also the {SAFEST} way found" if self.also_safest else self.role

    @property
    def label(self) -> str:
        return max((r.label for r in self.legs), key=LABEL_RANK.__getitem__, default=OK)

    @property
    def path(self) -> list[Point]:
        points: list[Point] = []
        for r in self.legs:
            points.extend(r.leg.path if not points else r.leg.path[1:])
        return points

    @property
    def length_m(self) -> float:
        return sum(r.leg.length_m for r in self.legs)

    @property
    def known_share(self) -> float:
        total = self.length_m
        known = sum(r.leg.length_m for r in self.legs if r.leg.route is not None)
        return known / total if total else 0.0

    @property
    def fast_flights(self) -> int:
        return sum(r.leg.route.fast_flights for r in self.legs if r.leg.route is not None)

    @property
    def reasons(self) -> list[tuple[str, str]]:
        """(where, reason) for every leg that is not OK."""
        return [(where(r.leg), reason) for r in self.legs for reason in r.reasons]


def where(leg: Leg) -> str:
    source = leg.route.name if leg.route else "no route data"
    turn = f" via {leg.via}" if leg.via else ""
    return f"{leg.start.name} -> {leg.end.name}{turn} ({source})"


class Planner:
    def __init__(
        self,
        task: Task,
        network: Network,
        fields: Sequence[SafeLandable],
        *,
        ratio: float,
        terrain: Terrain,
        safety: SafetySettings,
        settings: PlanSettings | None = None,
        cache: LegCache | None = None,
    ) -> None:
        self.task = task
        self.network = network
        self.fields = list(fields)
        self.ratio = ratio
        self.terrain = terrain
        self.safety = safety
        self.settings = settings or PlanSettings()
        start, finish = task.points[0], task.points[-1]
        self.start = Node("start", f"start {start.name}", start.lat_deg, start.lon_deg)
        self.finish = Node("finish", f"finish {finish.name}", finish.lat_deg, finish.lon_deg)
        self.areas = {
            name: Node("area", name, a.lat_deg, a.lon_deg) for name, a in network.areas.items()
        }
        self.cache = cache or LegCache()
        self._max_fast = max((r.fast_flights for r in network.routes), default=1) or 1
        self.finish_min_m_msl, self.finish_note = self._finish_minimum()

    def _finish_minimum(self) -> tuple[float | None, str]:
        """The task's minimum finish height in m MSL, and how the final glide treats it."""
        value = self.task.finish_min_m
        if value is None:
            return None, "no minimum finish height in the task file"
        if not self.task.finish_min_above_ground:
            return value, f"minimum finish height {value:.0f} m MSL"
        ground = float(self.terrain.heights_m(np.array([self.finish.lat_deg]),
                                              np.array([self.finish.lon_deg]))[0])  # fmt: skip
        if not math.isfinite(ground):
            return None, (f"minimum finish height {value:.0f} m above ground NOT included: "
                          "terrain at the finish unknown")  # fmt: skip
        return (
            ground + value,
            f"minimum finish height {value:.0f} m above ground = {ground + value:.0f} m MSL",
        )

    # --- legs -----------------------------------------------------------------------------
    def _reached(self, path: Sequence[Point], k: int) -> tuple[int, ...]:
        """Turnpoints k, k+1, ... (in order) whose cylinder the path enters."""
        tps = self.task.turnpoints
        out = []
        while k < len(tps):
            tp = tps[k]
            if tp.zone.kind != CYLINDER:
                break
            if distance_to_path_m((tp.lat_deg, tp.lon_deg), path) > tp.zone.radius_m:
                break
            out.append(k)
            k += 1
        return tuple(out)

    def _near(self, point: Point, nodes: Sequence[Node]) -> list[Node]:
        limit = self.settings.max_gap_km * 1000.0
        return [n for n in nodes if distance_m(*point, *n.point) <= limit]

    def legs_from(self, node: Node, k: int) -> list[Leg]:
        """Every leg that can follow ``node`` with ``k`` turnpoints reached."""
        tps = self.task.turnpoints
        areas = list(self.areas.values())
        legs: list[Leg] = []
        # every turnpoint reached: final glide from here, or known routes / gaps on the way
        limit_m = self.settings.max_gap_km * 1000
        if (k == len(tps) and node.kind == "area"
                and distance_m(*node.point, *self.finish.point) <= limit_m):  # fmt: skip
            legs.append(Leg(node, self.finish, (node.point, self.finish.point), None, (),
                                final=True))  # fmt: skip
        if node.kind == "area":
            for route in self.network.routes:
                if route.start == node.name:
                    legs.append(Leg(node, self.areas[route.end], route.path, route,
                                    self._reached(route.path, k)))  # fmt: skip
            for other in self._near(node.point, areas):
                if other.name != node.name:
                    path = (node.point, other.point)
                    legs.append(Leg(node, other, path, None, self._reached(path, k)))
        elif node.kind == "start":
            for other in self._near(node.point, areas):
                path = (node.point, other.point)
                legs.append(Leg(node, other, path, None, self._reached(path, k)))
        if k < len(tps):
            tp = tps[k]
            tp_point = (tp.lat_deg, tp.lon_deg)
            if distance_m(*node.point, *tp_point) <= self.settings.max_gap_km * 1000:
                if k == len(tps) - 1 and distance_m(*tp_point, *self.finish.point) <= (
                    self.settings.max_gap_km * 1000
                ):
                    turn_path: tuple[Point, ...] = (node.point, tp_point, self.finish.point)
                    legs.append(Leg(node, self.finish, turn_path, None, (k,), final=True,
                                    via=tp.name))  # fmt: skip
                for other in self._near(tp_point, areas):
                    via: tuple[Point, ...] = (node.point, tp_point, other.point)
                    after = self._reached((tp_point, other.point), k + 1)
                    legs.append(Leg(node, other, via, None, (k, *after), via=tp.name))
        return legs

    # --- heights and labels ---------------------------------------------------------------
    def result(self, leg: Leg) -> LegResult:
        key = (leg.key, leg.final)
        cached = self.cache.results.get(key)
        if cached is None:
            heights = self._heights(leg, with_return=True)
            label, reasons = self._label(leg, heights)
            cached = (heights, label, reasons)
            self.cache.results[key] = cached
        return LegResult(leg, *cached)

    def label(self, leg: Leg) -> str:
        """The leg's label from its commit height alone (no point of no return: fast)."""
        key = (leg.key, leg.final)
        cached = self.cache.labels.get(key)
        if cached is None:
            full = self.cache.results.get(key)
            if full is not None:
                cached = full[1]
            else:
                cached = self._label(leg, self._heights(leg, with_return=False))[0]
            self.cache.labels[key] = cached
        return cached

    def _heights(self, leg: Leg, *, with_return: bool) -> RouteHeights:
        """The safety engine's heights; on the final glide at least the minimum finish height
        plus the glide to the finish (no lift) and the GPS margin, rounded up."""
        heights = route_heights(leg.path, self.fields, ratio=self.ratio, terrain=self.terrain,
                                settings=self.safety, near_m=self.settings.near_fields_km * 1000,
                                with_return=with_return)  # fmt: skip
        if not leg.final or self.finish_min_m_msl is None or heights.commit_m_msl is None:
            return heights
        needed = self.finish_min_m_msl + leg.length_m / self.ratio + self.safety.gps_margin_m
        if needed <= heights.commit_m_msl:
            return heights
        return dataclasses.replace(heights, commit_m_msl=round_up_10(needed),
                                   limited_by=FINISH_HEIGHT)  # fmt: skip

    @staticmethod
    def open_ended(leg: Leg) -> bool:
        """The straight leg from the start line, or the straight final glide: no route can end at
        the start line or the finish, so missing route data is no reason for CAUTION there (PO,
        2026-12-01); their own reasons still apply. A leg through a turnpoint is not one."""
        return not leg.via and (leg.start.kind == "start" or leg.final)

    def _label(self, leg: Leg, heights: RouteHeights) -> tuple[str, tuple[str, ...]]:
        unsafe: list[str] = []
        caution: list[str] = []
        if heights.commit_m_msl is None:
            unsafe.append(f"no usable field reachable: {heights.no_field_reason}")
        if leg.route is not None:
            unsafe.extend(f"trap: {r}" for r in leg.route.landed_out_reasons)
            if leg.route.flights < MIN_ROUTE_FLIGHTS:
                caution.append(FEW_FLIGHTS.format(n=leg.route.flights))
        elif not self.open_ended(leg):
            caution.append(NO_ROUTE_DATA)
        area: NetArea | None = self.network.areas.get(leg.start.name)
        if heights.commit_m_msl is not None and leg.start.kind == "area" and area is not None:
            commit = heights.commit_m_msl
            if area.median_top_m_msl is None:
                caution.append(TOPS_UNKNOWN.format(area=area.name))
            elif area.p90_top_m_msl is not None and commit > area.p90_top_m_msl:
                unsafe.append(ABOVE_P90.format(commit=commit, area=area.name,
                                               top=area.p90_top_m_msl))  # fmt: skip
            elif commit > area.median_top_m_msl:
                caution.append(ABOVE_MEDIAN.format(commit=commit, area=area.name,
                                                   top=area.median_top_m_msl))  # fmt: skip
                if area.p90_top_m_msl is None:
                    caution.append(P90_UNKNOWN.format(area=area.name, n=area.tops_known))
        field_ = heights.commit_field
        if field_ is not None and field_.basis != CHECKED_BY_PO:
            caution.append(NOT_CHECKED.format(name=field_.name, basis=field_.basis))
        if heights.terrain_unknown:
            caution.append(TERRAIN_UNKNOWN)
        if leg.final and self.task.finish_min_m is not None and self.finish_min_m_msl is None:
            caution.append(self.finish_note)  # the finish rule could not be included
        label = UNSAFE if unsafe else CAUTION if caution else OK
        return label, tuple(unsafe + caution)

    # --- search ---------------------------------------------------------------------------
    def search(self, cost: Callable[[Leg], float]) -> list[Leg] | None:
        n = len(self.task.turnpoints)
        start_state = (self.start.name, 0)
        nodes = {self.start.name: self.start, self.finish.name: self.finish, **self.areas}
        best: dict[tuple[str, int], float] = {start_state: 0.0}
        back: dict[tuple[str, int], tuple[tuple[str, int], Leg]] = {}
        queue: list[tuple[float, int, tuple[str, int]]] = [(0.0, 0, start_state)]
        counter = itertools.count(1)
        while queue:
            d, _, state = heapq.heappop(queue)
            if d > best.get(state, math.inf):
                continue
            name, k = state
            if name == self.finish.name:
                if k == n:
                    legs = []
                    while state != start_state:
                        state, leg = back[state]
                        legs.append(leg)
                    return legs[::-1]
                continue
            for leg in self.legs_from(nodes[name], k):
                k2 = k + len(leg.reaches)
                if leg.final and k2 != n:
                    continue
                nxt = (leg.end.name, k2)
                nd = d + cost(leg)
                if nd < best.get(nxt, math.inf) - 1e-9:
                    best[nxt] = nd
                    back[nxt] = (state, leg)
                    heapq.heappush(queue, (nd, next(counter), nxt))
        return None

    def base_cost(self, leg: Leg) -> float:
        km = leg.length_m / 1000.0
        if leg.route is None:
            return km * self.settings.gap_factor
        share = min(1.0, leg.route.fast_flights / self._max_fast)
        return km * (1.0 - self.settings.popularity_bonus * share)

    def option(self, role: str, legs: list[Leg]) -> Option:
        option = Option(role, [self.result(leg) for leg in legs],
                        few_fields_km=self.settings.few_fields_km,
                        finish_note=self.finish_note)  # fmt: skip
        option.few_fields = self.few_fields(option.path)
        return option

    def options(self) -> list[Option]:
        found: list[Option] = []
        fast = self.search(self.base_cost)
        if fast is None:
            return []
        found.append(self.option(FAST, fast))
        safest = self.search(self.safe_cost)
        if safest is not None:
            found.append(self.option(SAFEST, safest))
        alternative = self.search(self.alternative_cost({leg.key for leg in fast}))
        if alternative is not None:
            found.append(self.option(ALTERNATIVE, alternative))
        return self.merge(found)

    def safe_cost(self, leg: Leg) -> float:
        base = self.base_cost(leg)
        label = self.label(leg)
        if label == UNSAFE:
            return base * self.settings.unsafe_factor
        if label == CAUTION:
            return base * self.settings.caution_factor
        return base

    def alternative_cost(self, used: set[LegKey]) -> Callable[[Leg], float]:
        def cost(leg: Leg) -> float:
            factor = self.settings.alternative_factor if leg.key in used else 1.0
            return self.base_cost(leg) * factor

        return cost

    def merge(self, found: list[Option]) -> list[Option]:
        """Options in the order fast, safest, alternative; nearly the same ways count as one."""
        kept: list[Option] = []
        for option in found:
            twin = next((other for other in kept if self.same(option, other)), None)
            if twin is None:
                kept.append(option)
            elif option.role == SAFEST:
                if LABEL_RANK[option.label] < LABEL_RANK[twin.label]:
                    kept.append(option)  # nearly the same way, but safer: show it (AC3)
                else:
                    twin.also_safest = True  # AC3: no safer way was found
        return kept[: self.settings.max_options]

    def same(self, a: Option, b: Option) -> bool:
        """More than ``same_share`` of either path lies within ``same_within_m`` of the other."""

        def share(p: Sequence[Point], q: Sequence[Point]) -> float:
            points = densify(p, 2000.0)
            near = sum(distance_to_path_m((x[0], x[1]), q) <= self.settings.same_within_m
                       for x in points)  # fmt: skip
            return near / len(points)

        pa, pb = a.path, b.path
        return min(share(pa, pb), share(pb, pa)) > self.settings.same_share

    def few_fields(self, path: Sequence[Point]) -> list[Stretch]:
        """Stretches where the nearest usable field (straight line) is beyond ``few_fields_km``."""
        limit = self.settings.few_fields_km * 1000.0
        usable = [f for f in self.fields if not f.emergency_only]
        stretches: list[Stretch] = []
        current: tuple[float, float, float] | None = None  # from, to, nearest
        for lat, lon, along in densify(path, 1000.0):
            nearest = min((distance_m(lat, lon, f.lat_deg, f.lon_deg) for f in usable),
                          default=math.inf)  # fmt: skip
            if nearest > limit:
                if current is None:
                    current = (along, along, nearest)
                else:
                    current = (current[0], along, max(current[2], nearest))
            elif current is not None:
                stretches.append(Stretch(current[0] / 1000, current[1] / 1000, current[2] / 1000))
                current = None
        if current is not None:
            stretches.append(Stretch(current[0] / 1000, current[1] / 1000, current[2] / 1000))
        return stretches


def turnpoint_text(tp: TaskPoint) -> str:
    return f"{tp.name} ({tp.zone.text()})"
