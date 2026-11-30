"""The assumptions behind every card, ``sections/assumptions.toml`` (spec 004, AC6)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class SettingsError(ValueError):
    """The assumptions file is missing a value or has an impossible one."""


@dataclass(frozen=True)
class Settings:
    polar_source: str
    polar_points: tuple[tuple[float, float], ...]  # (speed km/h, sink m/s), sink positive
    sink_factor: float
    wind_percentile: float
    wind_minimum_kmh: float
    arrival_above_field_m: float
    gps_margin_m: float
    terrain_clearance_m: float
    airspace_warning_m: float
    point_spacing_m: float
    path_sample_m: float
    highest_start_m: float

    def lines(self) -> list[str]:
        """The assumptions in plain words, printed on every card."""
        points = ", ".join(f"{v:.0f} km/h {s:.2f} m/s" for v, s in self.polar_points)
        return [
            f"Polar: {self.polar_source} ({points}), sink rate "
            f"{(self.sink_factor - 1) * 100:.0f} % worse than the book",
            f"Headwind on every glide: {self.wind_percentile:.0f}th percentile of past days' "
            f"wind, at least {self.wind_minimum_kmh:.0f} km/h",
            f"Arrival {self.arrival_above_field_m:.0f} m above the field; "
            f"{self.terrain_clearance_m:.0f} m above the terrain all the way; "
            f"+{self.gps_margin_m:.0f} m GPS margin; no lift, no warm-air credit",
            "Heights: GPS height above sea level (as on your LX9070)",
            "Fields: only those usable for safety heights (checked by you, or rated by "
            "streckenflug.at with a confirmed position)",
        ]


def _num(table: dict[str, object], key: str, low: float, high: float) -> float:
    value = table.get(key)
    if not isinstance(value, int | float) or isinstance(value, bool):
        raise SettingsError(f"'{key}' is missing or not a number")
    if not low <= float(value) <= high:
        raise SettingsError(f"'{key}' = {value} is outside {low:g}-{high:g}")
    return float(value)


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
    polar, wind = _table(data, "polar"), _table(data, "wind")
    margins, comp = _table(data, "margins"), _table(data, "computation")
    raw_points = polar.get("points")
    if not isinstance(raw_points, list) or len(raw_points) != 3:
        raise SettingsError("polar 'points' must be three [speed km/h, sink m/s] pairs")
    points = []
    for pair in raw_points:
        if not (isinstance(pair, list) and len(pair) == 2):
            raise SettingsError("polar 'points' must be three [speed km/h, sink m/s] pairs")
        speed = _num({"speed": pair[0]}, "speed", 50, 300)
        sink = _num({"sink": pair[1]}, "sink", 0.2, 5)
        points.append((speed, sink))
    if [p[0] for p in points] != sorted({p[0] for p in points}):
        raise SettingsError("polar 'points' must have three different speeds, slowest first")
    source = polar.get("source")
    return Settings(
        polar_source=str(source) if source else "unnamed polar",
        polar_points=tuple(points),
        sink_factor=_num(polar, "sink_factor", 1.0, 2.0),  # never better than the book
        wind_percentile=_num(wind, "percentile", 50, 100),
        wind_minimum_kmh=_num(wind, "minimum_kmh", 0, 80),
        arrival_above_field_m=_num(margins, "arrival_above_field_m", 100, 1000),
        gps_margin_m=_num(margins, "gps_margin_m", 30, 200),  # ADR-0011: at least 30 m
        terrain_clearance_m=_num(margins, "terrain_clearance_m", 50, 1000),
        airspace_warning_m=_num(margins, "airspace_warning_m", 300, 1000),  # ADR-0011
        point_spacing_m=_num(comp, "point_spacing_m", 50, 5000),
        path_sample_m=_num(comp, "path_sample_m", 5, 30),  # finer than the 30 m grid
        highest_start_m=_num(comp, "highest_start_m", 1000, 9000),
    )
