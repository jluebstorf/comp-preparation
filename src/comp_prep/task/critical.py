"""The critical points of one route option, in flying order (spec 006, AC6)."""

from __future__ import annotations

from dataclasses import dataclass

from comp_prep.routes.commit import RouteHeights
from comp_prep.task.planner import FINISH_HEIGHT, Option

COMMIT = "commit"
FINAL = "final glide"
PNR = "point of no return"
TRAP = "trap"
FEW_FIELDS = "few fields"
NO_FIELD = "no field"
NO_WAY_BACK = "no way back"


@dataclass(frozen=True)
class CriticalPoint:
    kind: str
    along_km: float  # from the start of the option
    lat_deg: float
    lon_deg: float
    where: str
    what: str
    height_m_msl: float | None  # the safety number (rounded up), if any
    note: str  # field it is based on, fast pilots' height, data behind it
    label: str  # OK / CAUTION / UNSAFE of the leg it belongs to
    target: str = ""  # commit / final glide / no field: where the leg goes
    computed: bool = False  # the height comes from no flights (ADR-0013): marked on the sheet
    reasons: tuple[str, ...] = ()  # why its leg is CAUTION or UNSAFE

    @property
    def height_text(self) -> str:
        return "" if self.height_m_msl is None else f"{self.height_m_msl:.0f} m"


def _observed(option_leg_route_fast_m: float | None, flights: int) -> str:
    if option_leg_route_fast_m is None:
        return f"fast pilots: too few ({flights})"
    return f"fast pilots left at {option_leg_route_fast_m:.0f} m ({flights} flights)"


def _action(final: bool, via: str, target: str) -> str:
    if final:
        return f"final glide via {via}" if via else "final glide"
    return f"leave for {target}"


def _way_back(h: RouteHeights, start_name: str, along: float, start: tuple[float, float],
              label: str) -> tuple[CriticalPoint | None, str]:  # fmt: skip
    """The point of no return, or a "no way back" point, and a note for the commit line.

    Three cases never look alike (spec 005 output keeps them apart too): no usable field near
    the start in reach; the start field out of reach already at the commit height (or terrain on
    the way back unknown); the way back open the whole way."""
    if h.start_field is None:
        return CriticalPoint(
            NO_WAY_BACK, along, *start, start_name,
            f"NO way back: no usable field near {start_name} in reach", None,
            "no field to return to from here", label,
        ), ""  # fmt: skip
    back = h.start_field.name
    if h.pnr_whole_way:
        return None, f"way back to {back} open the whole way"
    if h.pnr_point is None or h.pnr_along_m is None:
        return CriticalPoint(
            NO_WAY_BACK, along, *start, start_name,
            f"NO way back from the start: {back} out of reach at the commit height", None,
            "or terrain on the way back unknown", label,
        ), ""  # fmt: skip
    return CriticalPoint(
        PNR, along + h.pnr_along_m / 1000, *h.pnr_point,
        f"{h.pnr_along_m / 1000:.0f} km after {start_name}",
        f"point of no return (back to {back})", None,
        "from the commit height, no lift", label,
    ), ""  # fmt: skip


def critical_points(option: Option) -> list[CriticalPoint]:
    points: list[CriticalPoint] = []
    along = 0.0
    for result in option.legs:
        leg, h = result.leg, result.heights
        start_name = leg.start.name
        target = f"{leg.via}, then {leg.end.name}" if leg.via else leg.end.name
        source = (
            f"route {leg.route.name}, {leg.route.flights} pilots on {leg.route.days} days"
            if leg.route
            else "computed, no flights"
        )
        computed = leg.route is None
        if h.commit_m_msl is None:
            points.append(CriticalPoint(
                NO_FIELD, along, *leg.start.point, start_name,
                f"to {target}: NO usable field reachable", None,
                f"{h.no_field_reason}; {source}", result.label, target, computed,
                result.reasons,
            ))  # fmt: skip
        else:
            field = h.commit_field
            field_text = (
                f"field {field.name} {h.field_from_end_m / 1000:.0f} km from the end"
                if field is not None and h.field_from_end_m is not None
                else ""
            )
            parts = [source, field_text]
            if leg.route is not None:
                parts.append(_observed(leg.route.fast_start_m_msl, leg.route.fast_start_flights))
            if leg.final:
                parts.append(option.finish_note)
                if h.limited_by == FINISH_HEIGHT:
                    parts.append("this height is set by the minimum finish height")
            way_back, open_note = _way_back(h, start_name, along, leg.start.point, result.label)
            parts.append(open_note)
            points.append(CriticalPoint(
                FINAL if leg.final else COMMIT, along, *leg.start.point, start_name,
                f"{_action(leg.final, leg.via, target)}: at least",
                h.commit_m_msl, "; ".join(p for p in parts if p), result.label,
                target, computed, result.reasons,
            ))  # fmt: skip
            if way_back is not None:
                points.append(way_back)
        if leg.route is not None:
            for reason in leg.route.landed_out_reasons:
                points.append(CriticalPoint(
                    TRAP, along + leg.length_m / 1000, *leg.end.point, leg.end.name,
                    "TRAP: pilots often land out after here", None, reason, result.label,
                ))  # fmt: skip
        along += leg.length_m / 1000
    path = option.path
    for stretch in option.few_fields:
        # position: the middle of the stretch, found along the option's path
        lat, lon = _point_at(path, (stretch.from_km + stretch.to_km) / 2)
        points.append(CriticalPoint(
            FEW_FIELDS, stretch.from_km, lat, lon,
            f"km {stretch.from_km:.0f}-{stretch.to_km:.0f}",
            f"few fields: nearest usable field more than {option.few_fields_km:g} km away", None,
            f"up to {stretch.nearest_km:.0f} km to the nearest usable field (straight line)", "",
        ))  # fmt: skip
    points.sort(key=lambda p: p.along_km)
    return points


def _point_at(path: list[tuple[float, float]], km: float) -> tuple[float, float]:
    from comp_prep.routes.commit import densify

    best = path[0]
    for lat, lon, along in densify(path, 500.0):
        if along / 1000 > km:
            break
        best = (lat, lon)
    return best
