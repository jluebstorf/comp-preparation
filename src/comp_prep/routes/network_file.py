"""The climb areas and routes as one file for the task kneeboard (spec 006).

``comp-prep routes`` writes ``network.json`` next to the maps; ``comp-prep task`` reads it, so
that a task sheet takes seconds instead of re-reading every flight log. The file holds no
heights that depend on the fields: commit heights are calculated again by ``comp-prep task``
from the fields usable *now* (``landables_for_safety``), so a field the PO un-checks after
``comp-prep routes`` is never used from an old file.

No pilot names, competition numbers or flight ids: only counts, positions and median heights.
The file stays under ``data/`` (other pilots' flights, ADR-0007).
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from comp_prep.routes.inputs import ClimbRow
from comp_prep.routes.maps import Cluster, danger_group
from comp_prep.routes.network import Area, nearest_centre
from comp_prep.routes.routeview import MIN_OBSERVED_FLIGHTS, NO_FIELD_TRAP, RouteView
from comp_prep.routes.turns import TurnSpot

FORMAT = "comp-prep network 3"  # 3: AAT turn spots and typical AAT speed (spec 006 step 2)
P90_MIN_TOPS = 10  # fewer known tops: no 90th percentile (one climb in ten needs ten climbs)
MAX_FILE_BYTES = 50_000_000
POSITION_DECIMALS = 4  # about 10 m: plenty for a map (cluster centres only; file stays in data/)


class NetworkFileError(ValueError):
    """The network file is missing, damaged or from another version."""


@dataclass(frozen=True)
class NetArea:
    name: str
    lat_deg: float
    lon_deg: float
    flights: int
    median_top_m_msl: float | None  # median top of its climbs (GPS); None: fewer than 3 known
    p90_top_m_msl: float | None  # 90th percentile of the tops; None: fewer than P90_MIN_TOPS
    tops_known: int


@dataclass(frozen=True)
class NetRoute:
    name: str
    start: str  # area name
    end: str
    path: tuple[tuple[float, float], ...]
    flights: int
    days: int
    fast_flights: int
    reached_share: float
    landed_out_reasons: tuple[str, ...]  # trap reasons from past flights (not "no field")
    fast_start_m_msl: float | None
    fast_start_flights: int


@dataclass(frozen=True)
class NetDanger:
    kind: str  # outlanding / landed at an airfield / low save
    lat_deg: float
    lon_deg: float
    events: int


@dataclass(frozen=True)
class Network:
    areas: dict[str, NetArea]
    routes: list[NetRoute]
    danger: list[NetDanger]
    turn_spots: list[TurnSpot] = dataclasses.field(default_factory=list)
    aat_speed_kmh: float | None = None  # typical past AAT speed of the fast 15 m pilots
    aat_speed_days: int = 0


def area_tops(
    areas: Sequence[Area], climbs: Sequence[tuple[str, ClimbRow]], radius_m: float
) -> dict[str, tuple[float | None, float | None, int]]:
    """Median and 90th percentile climb top (GPS, m MSL) per area and how many tops they come
    from (spec 006 AC5, PO 2026-12-01)."""
    centres = [(a.lat_deg, a.lon_deg) for a in areas]
    tops: dict[int, list[float]] = {}
    for _, climb in climbs:
        if not math.isfinite(climb.top_gps_m):
            continue
        i = nearest_centre((climb.lat_deg, climb.lon_deg), centres, radius_m)
        if i is not None:
            tops.setdefault(i, []).append(climb.top_gps_m)
    out: dict[str, tuple[float | None, float | None, int]] = {}
    for i, area in enumerate(areas):
        known = tops.get(i, [])
        median = statistics.median(known) if len(known) >= MIN_OBSERVED_FLIGHTS else None
        p90 = (
            statistics.quantiles(known, n=10, method="inclusive")[-1]
            if len(known) >= P90_MIN_TOPS
            else None
        )
        out[area.name] = (median, p90, len(known))
    return out


def _r(value: float) -> float:
    return round(value, POSITION_DECIMALS)


def write_network(
    path: Path,
    areas: Sequence[Area],
    tops: dict[str, tuple[float | None, float | None, int]],
    views: Sequence[RouteView],
    clusters: Sequence[Cluster],
    turn_spots: Sequence[TurnSpot] = (),
    aat_speed: tuple[float | None, int] = (None, 0),
) -> None:
    data = {
        "format": FORMAT,
        "aat_speed_kmh": None if aat_speed[0] is None else round(aat_speed[0], 1),
        "aat_speed_days": aat_speed[1],
        "turn_spots": [
            {
                "name": t.name,
                "lat": _r(t.lat_deg),
                "lon": _r(t.lon_deg),
                "flights": t.flights,
                "days": t.days,
            }
            for t in turn_spots
        ],
        "areas": [
            {
                "name": a.name,
                "lat": _r(a.lat_deg),
                "lon": _r(a.lon_deg),
                "flights": a.flights,
                "median_top_m_msl": tops[a.name][0],
                "p90_top_m_msl": tops[a.name][1],
                "tops_known": tops[a.name][2],
            }
            for a in areas
        ],
        "routes": [
            {
                "name": v.route.name,
                "start": v.route.start.name,
                "end": v.route.end.name,
                "path": [[_r(p[0]), _r(p[1])] for p in v.route.path],
                "flights": v.route.flights,
                "days": v.route.days,
                "fast_flights": v.route.fast_flights,
                "reached_share": round(v.route.reached_share, 3),
                "landed_out_reasons": [r for r in v.trap_reasons if r != NO_FIELD_TRAP],
                "fast_start_m_msl": v.fast_start.median_m_msl,
                "fast_start_flights": v.fast_start.flights,
            }
            for v in views
        ],
        "danger": [
            {
                "kind": danger_group(c.kind),
                "lat": _r(c.lat_deg),
                "lon": _r(c.lon_deg),
                "events": len(c.events),
            }
            for c in clusters
        ],
    }
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, allow_nan=False), encoding="utf-8")
    os.replace(tmp, path)


def _float_or_none(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"expected a number, got {value!r}")
    if not math.isfinite(value):
        raise ValueError(f"expected a finite number, got {value!r}")
    return float(value)


def _finite(value: object) -> float:
    number = _float_or_none(value)
    if number is None:
        raise ValueError("a position is missing")
    return number


def read_network(path: Path) -> Network:
    if not path.is_file():
        raise NetworkFileError(f"{path} does not exist; run comp-prep routes first")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise NetworkFileError(f"{path} is larger than expected; run comp-prep routes again")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise NetworkFileError(f"{path} is from another version; run comp-prep routes again")
        areas = {
            a["name"]: NetArea(
                str(a["name"]), float(a["lat"]), float(a["lon"]), int(a["flights"]),
                _float_or_none(a["median_top_m_msl"]), _float_or_none(a["p90_top_m_msl"]),
                int(a["tops_known"]),
            )
            for a in data["areas"]
        }  # fmt: skip
        routes = [
            NetRoute(
                name=str(r["name"]),
                start=str(r["start"]),
                end=str(r["end"]),
                path=tuple((float(p[0]), float(p[1])) for p in r["path"]),
                flights=int(r["flights"]),
                days=int(r["days"]),
                fast_flights=int(r["fast_flights"]),
                reached_share=float(r["reached_share"]),
                landed_out_reasons=tuple(str(x) for x in r["landed_out_reasons"]),
                fast_start_m_msl=_float_or_none(r["fast_start_m_msl"]),
                fast_start_flights=int(r["fast_start_flights"]),
            )
            for r in data["routes"]
        ]
        danger = [
            NetDanger(str(d["kind"]), float(d["lat"]), float(d["lon"]), int(d["events"]))
            for d in data["danger"]
        ]
        spots = [
            TurnSpot(str(t["name"]), _finite(t["lat"]), _finite(t["lon"]), int(t["flights"]),
                     int(t["days"]))
            for t in data["turn_spots"]
        ]  # fmt: skip
        speed = _float_or_none(data["aat_speed_kmh"])
        speed_days = int(data["aat_speed_days"])
    except NetworkFileError:
        raise
    except (OSError, ValueError, KeyError, TypeError, IndexError) as error:
        raise NetworkFileError(
            f"{path} is damaged ({type(error).__name__}); run comp-prep routes again"
        ) from None
    for route in routes:
        if route.start not in areas or route.end not in areas or len(route.path) < 2:
            raise NetworkFileError(f"{path} is damaged (route {route.name}); run comp-prep "
                                   "routes again")  # fmt: skip
    return Network(areas, routes, danger, spots, speed, speed_days)
