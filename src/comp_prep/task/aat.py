"""Assigned area tasks: where to turn in each area, and the route options (spec 006, AC11-AC12).

Safety-critical in the same way as the racing planner, and built on it: a combination of turn
choices becomes a racing task whose turnpoints are the chosen turns (each a small cylinder: a
known route passing that close counts as turning there), and the racing ``Planner`` finds the
ways around it with every height from the spec 004/005 engine. **The speed never touches a
height**: it only says how far the plan goes (planned distance / speed = planned time).

**Turn choices** per area (PO 2026-12-01): the climb areas inside it, the fast pilots' past turn
spots inside it, and depth points (near edge, 1/4, 1/2, 3/4, full depth; "computed").

**Fit to the time**: target = minimum time + ``target_extra_s``; a combination is on target if
its planned time is from the target to ``window_s`` above it. Of those, the ones built most on
flown places (turn spots, then climb areas with routes, then other climb areas, then depth
points) are planned (at most ``max_combos``); the options are picked over all of them as for a
racing task (most flown by fast pilots, safest, alternative). If none is on target: the nearest
above the target ("you finish late" when above the window), else the longest ("task ends
early").

**Shorten and extend** (AC12): per area, the nearer and farther choices that change the planned
time by at least ``step_s``, each planned again with the other turns kept, showing its time
change, commit height and label.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import numpy as np

from comp_prep.cards.settings import Settings as SafetySettings
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import SafeLandable
from comp_prep.geo.terrain import Terrain
from comp_prep.routes.network_file import Network
from comp_prep.task.areas import Area, areas_of
from comp_prep.task.model import CYLINDER, TURN, Task, TaskPoint, Zone
from comp_prep.task.planner import (
    ALTERNATIVE,
    FAST,
    LABEL_RANK,
    SAFEST,
    UNSAFE,
    Leg,
    LegCache,
    LegKey,
    LegResult,
    Option,
    Planner,
    PlanSettings,
)

Point = tuple[float, float]

CLIMB_AREA = "climb area"
TURN_SPOT = "turn spot"
DEPTH = "depth point"
DEPTHS = {0.0: "near edge", 0.25: "1/4 deep", 0.5: "1/2 deep", 0.75: "3/4 deep", 1.0: "far edge"}
NEARER = "nearer"
PLANNED = "planned"
FARTHER = "farther"

UNREACHED = (
    "the turns that fit the time best cannot be reached on known routes or gaps: "
    "the next best turns are used"
)
NO_TIME_FIT = "the plan is {m:.0f} min {how} the target"
TOO_SHORT = "task ends early at this speed: {m:.0f} min short - turn deeper than the known places"
TOO_LONG = "you finish late at this speed: {m:.0f} min over even with the nearest turns"
LATE = "no turns fit the time exactly: the plan is {m:.0f} min over the target"


@dataclass(frozen=True)
class AatSettings:
    target_extra_s: float = 300.0  # PO 2026-12-01: minimum time + 5 minutes
    window_s: float = 900.0  # up to 15 minutes above the target counts as on target
    step_s: float = 300.0  # a nearer / farther turn changes the time by at least 5 minutes
    turn_within_max_m: float = 3000.0  # a route passing this close turns at a choice ...
    # ... but never farther than the choice is from the area's edge (else it turns outside)
    max_combos: int = 6
    max_fallback: int = 30  # combinations tried, a few at a time, if none of the best works
    max_enumerated: int = 400_000


@dataclass(frozen=True)
class TurnChoice:
    area: int  # among the turnpoints (0-based)
    area_name: str
    name: str  # node name for the planner (unique)
    kind: str  # CLIMB_AREA / TURN_SPOT / DEPTH
    point: Point
    flights: int  # fast pilots who turned here (turn spot) or flights through it (climb area)
    within_m: float  # a route passing this close turns here
    rank: int  # 0 turn spot, 1 climb area with routes, 2 other climb area, 3 depth point

    @property
    def text(self) -> str:
        if self.kind == TURN_SPOT:
            return f"fast pilots' turn spot {self.name} ({self.flights} flights)"
        if self.kind == CLIMB_AREA:
            return f"climb area {self.name}"
        return f"{self.name} (computed)"


@dataclass(frozen=True)
class TurnRow:
    role: str  # NEARER / PLANNED / FARTHER
    choice: TurnChoice
    delta_m: float  # planned distance change against the plan
    delta_s: float
    commit_m_msl: float | None  # highest commit height of the legs into and out of the turn
    no_field: bool  # a leg into or out of the turn has no usable field in reach
    label: str
    reasons: tuple[str, ...]
    be_here_s: float | None  # planned row: time after the start to be at the turn


@dataclass(frozen=True)
class AreaTurns:
    area: Area
    rows: tuple[TurnRow, ...]


@dataclass
class AatPlan:
    speed_kmh: float
    speed_note: str
    min_time_s: float
    choices: tuple[TurnChoice, ...]
    planned_m: float
    note: str = ""  # task too short / too long at this speed
    areas: list[AreaTurns] = field(default_factory=list)

    @property
    def planned_s(self) -> float:
        return self.planned_m / (self.speed_kmh / 3.6)


def hm(seconds: float, *, signed: bool = False) -> str:
    """h:mm, rounded half up on the minute (the same either side of zero); ``signed`` puts a
    "+" before a time above zero (a change)."""
    minutes = math.floor(abs(seconds) / 60 + 0.5)
    sign = "-" if seconds < 0 and minutes else "+" if signed and minutes else ""
    return f"{sign}{minutes // 60}:{minutes % 60:02d}"


def planned_distance_m(task: Task, choices: Sequence[TurnChoice]) -> float:
    points = [(task.points[0].lat_deg, task.points[0].lon_deg), *(c.point for c in choices),
              (task.points[-1].lat_deg, task.points[-1].lon_deg)]  # fmt: skip
    return sum(distance_m(*a, *b) for a, b in itertools.pairwise(points))


def turn_choices(area: Area, network: Network, settings: AatSettings) -> list[TurnChoice]:
    """Every turn choice in ``area``: climb areas, the fast pilots' turn spots, depth points."""
    ends = {r.start for r in network.routes} | {r.end for r in network.routes}

    def within(point: Point) -> float:
        room = area.room_m(point)
        return min(settings.turn_within_max_m, room)

    out: list[TurnChoice] = []
    for a in network.areas.values():
        point = (a.lat_deg, a.lon_deg)
        if area.contains(point):
            out.append(TurnChoice(area.index, area.name, a.name, CLIMB_AREA, point, a.flights,
                                  within(point), 1 if a.name in ends else 2))  # fmt: skip
    for spot in network.turn_spots:
        point = (spot.lat_deg, spot.lon_deg)
        if area.contains(point):
            out.append(TurnChoice(area.index, area.name, spot.name, TURN_SPOT, point,
                                  spot.flights, within(point), 0))  # fmt: skip
    for fraction, point in area.depth_points(tuple(DEPTHS)):
        out.append(TurnChoice(area.index, area.name, f"{area.name} {DEPTHS[fraction]}", DEPTH,
                              point, 0, within(point), 3))  # fmt: skip
    return out


def _distance_table(task: Task, choices: list[list[TurnChoice]]) -> tuple[np.ndarray, np.ndarray]:
    """All combinations (one choice per area) as index rows, with their planned distances."""
    start = (task.points[0].lat_deg, task.points[0].lon_deg)
    finish = (task.points[-1].lat_deg, task.points[-1].lon_deg)
    combos = np.array([[i] for i in range(len(choices[0]))], dtype=np.int32)
    dist = np.array([distance_m(*start, *c.point) for c in choices[0]])
    for k in range(1, len(choices)):
        step = np.array([[distance_m(*a.point, *b.point) for b in choices[k]]
                         for a in choices[k - 1]])  # fmt: skip
        n = len(choices[k])
        dist = (dist[:, None] + step[combos[:, -1]]).reshape(-1)
        combos = np.concatenate([np.repeat(combos, n, axis=0),
                                 np.tile(np.arange(n, dtype=np.int32), len(combos))[:, None]],
                                axis=1)  # fmt: skip
    dist = dist + np.array([distance_m(*c.point, *finish) for c in choices[-1]])[combos[:, -1]]
    return combos, dist


def _thin(choices: list[list[TurnChoice]], limit: int) -> list[list[TurnChoice]]:
    """Fewer choices per area (depth points and the busiest places kept) until all combinations
    fit ``limit``."""
    lists = [list(c) for c in choices]
    while math.prod(len(c) for c in lists) > limit:
        k = max(range(len(lists)), key=lambda i: len(lists[i]))
        known = [c for c in lists[k] if c.kind != DEPTH]
        if not known:
            break
        weakest = min(known, key=lambda c: (-c.rank, c.flights))
        lists[k].remove(weakest)
    return lists


@dataclass(frozen=True)
class Fit:
    combos: list[tuple[TurnChoice, ...]]  # to plan, best first
    note: str
    more: list[tuple[TurnChoice, ...]] = field(default_factory=list)  # next best, if none works


def fit_to_time(task: Task, choices: list[list[TurnChoice]], speed_ms: float, min_time_s: float,
                settings: AatSettings) -> Fit:  # fmt: skip
    choices = _thin(choices, settings.max_enumerated)
    combos, dist = _distance_table(task, choices)
    low = speed_ms * (min_time_s + settings.target_extra_s)
    high = low + speed_ms * settings.window_s
    rank = sum(np.array([c.rank for c in choices[k]])[combos[:, k]] for k in range(len(choices)))
    on = np.flatnonzero((dist >= low) & (dist <= high))
    note = ""
    if on.size:
        order = on[np.lexsort((dist[on], rank[on]))][: settings.max_combos]
    elif (dist >= low).any():
        above = np.flatnonzero(dist >= low)
        order = above[[int(np.argmin(dist[above]))]]
        note = LATE.format(m=(dist[order[0]] - low) / speed_ms / 60)
        if dist.min() > high:
            note = TOO_LONG.format(m=(dist.min() - low) / speed_ms / 60)
    else:
        order = np.array([int(np.argmax(dist))])
        note = TOO_SHORT.format(m=(low - dist[order[0]]) / speed_ms / 60)
    picked = [tuple(choices[k][i] for k, i in enumerate(combos[j])) for j in order]
    # next best: nearest to the target window first (minutes off it), then most flown places
    off = np.where(dist < low, low - dist, np.where(dist > high, dist - high, 0.0)) / speed_ms
    taken = set(order.tolist())
    nxt = [j for j in np.lexsort((dist, rank, np.round(off / 60.0))) if j not in taken]
    more = [tuple(choices[k][i] for k, i in enumerate(combos[j]))
            for j in nxt[: settings.max_fallback]]  # fmt: skip
    return Fit(picked, note, more)


def racing_task(task: Task, combo: Sequence[TurnChoice]) -> Task:
    """The AAT with each area replaced by its chosen turn (a small cylinder)."""
    turns = tuple(TaskPoint(TURN, c.name, c.point[0], c.point[1], Zone(CYLINDER, c.within_m))
                  for c in combo)  # fmt: skip
    return Task(task.name, (task.points[0], *turns, task.points[-1]), False, None, task.warnings,
                task.finish_min_m, task.finish_min_above_ground)  # fmt: skip


class AatPlanner:
    def __init__(
        self,
        task: Task,
        network: Network,
        fields: Sequence[SafeLandable],
        *,
        speed_kmh: float,
        speed_note: str,
        ratio: float,
        terrain: Terrain,
        safety: SafetySettings,
        settings: PlanSettings | None = None,
        aat: AatSettings | None = None,
    ) -> None:
        if task.task_time_s is None:
            raise ValueError("an AAT needs its minimum time")
        self.task = task
        self.network = network
        self.fields = list(fields)
        self.speed_kmh = speed_kmh
        self.speed_note = speed_note
        self.ratio = ratio
        self.terrain = terrain
        self.safety = safety
        self.settings = settings or PlanSettings()
        self.aat = aat or AatSettings()
        self.cache = LegCache()
        self.areas = areas_of(task)
        self.choices = [turn_choices(a, network, self.aat) for a in self.areas]
        self._planners: dict[tuple[str, ...], Planner] = {}
        self._fast_keys: set[LegKey] = set()

    @property
    def speed_ms(self) -> float:
        return self.speed_kmh / 3.6

    def planner(self, combo: Sequence[TurnChoice]) -> Planner:
        key = tuple(c.name for c in combo)
        found = self._planners.get(key)
        if found is None:
            found = Planner(racing_task(self.task, combo), self.network, self.fields,
                            ratio=self.ratio, terrain=self.terrain, safety=self.safety,
                            settings=self.settings, cache=self.cache)  # fmt: skip
            self._planners[key] = found
        return found

    def _best(
        self,
        combos: Sequence[tuple[TurnChoice, ...]],
        cost: Callable[[Planner], Callable[[Leg], float]],
    ) -> tuple[tuple[TurnChoice, ...], list[Leg]] | None:
        best: tuple[float, tuple[TurnChoice, ...], list[Leg]] | None = None
        for combo in combos:
            planner = self.planner(combo)
            leg_cost = cost(planner)
            legs = planner.search(leg_cost)
            if legs is None:
                continue
            total = sum(leg_cost(leg) for leg in legs)
            if best is None or total < best[0] - 1e-9:
                best = (total, combo, legs)
        return None if best is None else (best[1], best[2])

    def options(self) -> list[Option]:
        if any(not c for c in self.choices):
            return []
        fit = fit_to_time(self.task, self.choices, self.speed_ms, self.task.task_time_s or 0.0,
                          self.aat)  # fmt: skip
        found: list[tuple[Option, tuple[TurnChoice, ...]]] = []
        combos, rest = fit.combos, list(fit.more)
        fast = self._best(combos, lambda p: p.base_cost)
        while fast is None and rest:  # none of the best can be reached: try the next ones
            combos, rest = rest[: self.aat.max_combos], rest[self.aat.max_combos :]
            fast = self._best(combos, lambda p: p.base_cost)
        if fast is None:
            return []
        found.append((self.planner(fast[0]).option(FAST, fast[1]), fast[0]))
        safest = self._best(combos, lambda p: p.safe_cost)
        if safest is not None:
            found.append((self.planner(safest[0]).option(SAFEST, safest[1]), safest[0]))
        used = {leg.key for leg in fast[1]}
        self._fast_keys = used
        alternative = self._best(combos, lambda p: p.alternative_cost(used))
        if alternative is not None:
            found.append((self.planner(alternative[0]).option(ALTERNATIVE, alternative[1]),
                          alternative[0]))  # fmt: skip
        combo_of = {id(option): combo for option, combo in found}
        kept = self.planner(fast[0]).merge([option for option, _ in found])
        for option in kept:
            combo = combo_of[id(option)]
            planned = planned_distance_m(self.task, combo)
            note = fit.note if combo in fit.combos else self._fallback_note(planned)
            option.aat = AatPlan(self.speed_kmh, self.speed_note, self.task.task_time_s or 0.0,
                                 combo, planned, note)  # fmt: skip
            option.aat.areas = [self._area_turns(option, combo, i) for i in range(len(combo))]
        return kept

    def _fallback_note(self, planned_m: float) -> str:
        """Why the plan is not the best fit, and how far off the time it is."""
        low = self.speed_ms * ((self.task.task_time_s or 0.0) + self.aat.target_extra_s)
        high = low + self.speed_ms * self.aat.window_s
        if planned_m < low:
            return f"{UNREACHED}; " + NO_TIME_FIT.format(m=(low - planned_m) / self.speed_ms / 60,
                                                         how="short of")  # fmt: skip
        if planned_m > high:
            return f"{UNREACHED}; " + NO_TIME_FIT.format(m=(planned_m - low) / self.speed_ms / 60,
                                                         how="over")  # fmt: skip
        return UNREACHED

    # --- shorten and extend ---------------------------------------------------------------
    def _turn_part(
        self, legs: Sequence[LegResult], k: int
    ) -> tuple[float | None, bool, str, tuple[str, ...]]:
        """The legs into and out of turn ``k``: highest commit height, no field, worst label."""
        into = next((i for i, r in enumerate(legs) if k in r.leg.reaches), None)
        if into is None:  # every way around the task reaches every turn: a bug if not
            raise ValueError(f"turn {k + 1} is not on the planned way")
        part = list(legs[into : into + 2])
        heights = [r.heights.commit_m_msl for r in part]
        no_field = any(h is None for h in heights)
        commit = max((h for h in heights if h is not None), default=None)
        label = max((r.label for r in part), key=LABEL_RANK.__getitem__)
        reasons = tuple(dict.fromkeys(reason for r in part for reason in r.reasons))
        return commit, no_field, label, reasons

    def _cost_for(self, role: str, planner: Planner) -> Callable[[Leg], float]:
        """The same search as the option's own, so a row's heights belong to the way the option
        would fly with that turn."""
        if role == SAFEST:
            return planner.safe_cost
        if role == ALTERNATIVE:
            return planner.alternative_cost(self._fast_keys)
        return planner.base_cost

    def _area_turns(self, option: Option, combo: tuple[TurnChoice, ...], k: int) -> AreaTurns:
        planned_m = planned_distance_m(self.task, combo)
        step_m = self.speed_ms * self.aat.step_s
        commit, no_field, label, reasons = self._turn_part(option.legs, k)
        before_m = planned_distance_m(self.task, combo[: k + 1]) - distance_m(
            *combo[k].point, self.task.points[-1].lat_deg, self.task.points[-1].lon_deg
        )
        rows = [TurnRow(PLANNED, combo[k], 0.0, 0.0, commit, no_field, label, reasons,
                        before_m / self.speed_ms)]  # fmt: skip
        others = []
        for choice in self.choices[k]:
            if choice.name == combo[k].name:
                continue
            swapped = (*combo[:k], choice, *combo[k + 1 :])
            others.append((planned_distance_m(self.task, swapped) - planned_m, choice, swapped))
        shorter = [o for o in others if o[0] <= -step_m]
        longer = [o for o in others if o[0] >= step_m]
        picks = []
        if shorter:
            picks.append((NEARER, max(shorter, key=lambda o: (o[0], -o[1].rank))))
        if longer:
            picks.append((FARTHER, min(longer, key=lambda o: (o[0], o[1].rank))))
        for role, (delta_m, choice, swapped) in picks:
            planner = self.planner(swapped)
            legs = planner.search(self._cost_for(option.role, planner))
            if legs is None:
                rows.append(TurnRow(role, choice, delta_m, delta_m / self.speed_ms, None, True,
                                    UNSAFE, ("no way around the task with this turn",),
                                    None))  # fmt: skip
                continue
            results = [planner.result(leg) for leg in legs]
            c, nf, lab, why = self._turn_part(results, k)
            rows.append(TurnRow(role, choice, delta_m, delta_m / self.speed_ms, c, nf, lab, why,
                                None))  # fmt: skip
        order = {NEARER: 0, PLANNED: 1, FARTHER: 2}
        rows.sort(key=lambda r: order[r.role])
        return AreaTurns(self.areas[k], tuple(rows))
