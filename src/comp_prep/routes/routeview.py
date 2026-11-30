"""One route with its heights, observed heights and trap warning, ready to print (AC4-AC6)."""

from __future__ import annotations

import statistics
from dataclasses import dataclass

from comp_prep.routes.commit import RouteHeights
from comp_prep.routes.network import Route
from comp_prep.routes.settings import Settings

NO_FIELD_TRAP = "no usable field at the end"


@dataclass(frozen=True)
class Observed:
    """Median GPS height (m MSL) and how many flights it comes from."""

    median_m_msl: float | None
    flights: int


@dataclass(frozen=True)
class RouteView:
    route: Route
    heights: RouteHeights
    trap_reasons: tuple[str, ...]
    fast_start: Observed
    fast_arrival: Observed
    all_start: Observed
    all_arrival: Observed

    @property
    def trap(self) -> bool:
        return bool(self.trap_reasons)


MIN_OBSERVED_FLIGHTS = 3  # fewer: "too few" (one pilot's height is no typical value)


def _observed(values: list[float | None]) -> Observed:
    known = [v for v in values if v is not None]
    if len(known) < MIN_OBSERVED_FLIGHTS:
        return Observed(None, len(known))
    return Observed(statistics.median(known), len(known))


def trap_reasons(route: Route, heights: RouteHeights, settings: Settings) -> tuple[str, ...]:
    reasons = []
    if heights.commit_m_msl is None:
        reasons.append(NO_FIELD_TRAP)
    landed = route.landed_out_after
    if landed >= settings.trap_min_cases and landed / route.flights >= settings.trap_share:
        reasons.append(
            f"{landed} of {route.flights} pilots landed out within "
            f"{settings.trap_after_m / 1000:g} km after the end"
        )
    return tuple(reasons)


def route_view(route: Route, heights: RouteHeights, settings: Settings) -> RouteView:
    fast = [h for h in route.hops if h.fast]
    return RouteView(
        route=route,
        heights=heights,
        trap_reasons=trap_reasons(route, heights, settings),
        fast_start=_observed([h.start_m_msl for h in fast]),
        fast_arrival=_observed([h.arrival_m_msl for h in fast]),
        all_start=_observed([h.start_m_msl for h in route.hops]),
        all_arrival=_observed([h.arrival_m_msl for h in route.hops]),
    )
