"""The thresholds for maps and routes, ``routes/settings.toml`` (spec 005, AC8)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    """The settings file is missing a value or has an impossible one."""


@dataclass(frozen=True)
class Settings:
    square_km: float
    origin_lat: float
    origin_lon: float
    reference_lat: float
    min_flights_shown: int
    traffic_map_min_flights: int
    traffic_map_quiet_min_flights: int
    thermal_map_min_flights: int
    weak_below_flights: int
    min_climb_gain_m: float
    fast_divisor: int
    airfield_radius_m: float
    low_save_below_m: float
    valley_floor_radius_m: float
    low_save_away_m: float
    low_point_before_s: float
    engine_min_s: float
    engine_min_gain_m: float
    cluster_m: float
    area_radius_m: float
    area_min_flights: int
    route_min_flights: int
    route_min_days: int
    route_map_min_flights: int
    path_points: int
    fields_near_m: float
    trap_share: float
    trap_min_cases: int
    trap_after_m: float


def _num(table: dict[str, object], key: str, low: float, high: float) -> float:
    value = table.get(key)
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise SettingsError(f"'{key}' is missing or not a number")
    if not low <= float(value) <= high:
        raise SettingsError(f"'{key}' = {value} is outside {low:g}-{high:g}")
    return float(value)


def _int(table: dict[str, object], key: str, low: int, high: int) -> int:
    value = _num(table, key, low, high)
    if value != int(value):
        raise SettingsError(f"'{key}' = {value} must be a whole number")
    return int(value)


def _table(data: dict[str, object], name: str) -> dict[str, object]:
    table = data.get(name)
    if not isinstance(table, dict):
        raise SettingsError(f"section [{name}] is missing")
    return table


def read_settings(path: Path) -> Settings:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise SettingsError(f"{path} does not exist") from None
    except UnicodeDecodeError:
        raise SettingsError(f"{path} is not saved as UTF-8 text") from None
    except OSError as error:
        raise SettingsError(f"{path} cannot be read ({error})") from None
    except tomllib.TOMLDecodeError as error:
        raise SettingsError(f"{path} cannot be read ({error})") from None
    grid, maps, danger = _table(data, "grid"), _table(data, "maps"), _table(data, "danger")
    routes = _table(data, "routes")
    return Settings(
        square_km=_num(grid, "square_km", 0.25, 20),
        origin_lat=_num(grid, "origin_lat", -80, 80),
        origin_lon=_num(grid, "origin_lon", -180, 180),
        reference_lat=_num(grid, "reference_lat", -80, 80),
        min_flights_shown=_int(maps, "min_flights_shown", 1, 1000),
        traffic_map_min_flights=_int(maps, "traffic_map_min_flights", 1, 1000),
        traffic_map_quiet_min_flights=_int(maps, "traffic_map_quiet_min_flights", 1, 1000),
        thermal_map_min_flights=_int(maps, "thermal_map_min_flights", 1, 1000),
        weak_below_flights=_int(maps, "weak_below_flights", 1, 1000),
        min_climb_gain_m=_num(maps, "min_climb_gain_m", 0, 3000),
        fast_divisor=_int(maps, "fast_divisor", 1, 10),
        airfield_radius_m=_num(danger, "airfield_radius_km", 0.5, 10) * 1000,
        low_save_below_m=_num(danger, "low_save_below_m", 50, 1500),
        valley_floor_radius_m=_num(danger, "valley_floor_radius_km", 0.25, 10) * 1000,
        low_save_away_m=_num(danger, "low_save_away_km", 0, 20) * 1000,
        low_point_before_s=_num(danger, "low_point_before_s", 0, 900),
        engine_min_s=_num(danger, "engine_min_s", 0, 3600),
        engine_min_gain_m=_num(danger, "engine_min_gain_m", 0, 1000),
        cluster_m=_num(danger, "cluster_km", 0.5, 20) * 1000,
        area_radius_m=_num(routes, "area_radius_km", 0.5, 20) * 1000,
        area_min_flights=_int(routes, "area_min_flights", 1, 1000),
        route_min_flights=_int(routes, "route_min_flights", 1, 1000),
        route_min_days=_int(routes, "route_min_days", 1, 100),
        route_map_min_flights=_int(routes, "route_map_min_flights", 1, 1000),
        path_points=_int(routes, "path_points", 3, 200),
        fields_near_m=_num(routes, "fields_near_km", 0.5, 20) * 1000,
        trap_share=_num(routes, "trap_share", 0.01, 1.0),
        trap_min_cases=_int(routes, "trap_min_cases", 1, 100),
        trap_after_m=_num(routes, "trap_after_km", 1, 100) * 1000,
    )
