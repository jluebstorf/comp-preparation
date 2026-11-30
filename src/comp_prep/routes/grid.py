"""A fixed grid of square cells in kilometres over the competition area (spec 005, AC1-AC2).

Positions are projected onto a flat plane around ``reference_lat`` (east-west distances shrink
with the cosine of the latitude). Over the Rieti area (about 41.5-43.8 N) a 1 km square is
between 0.97 and 1.03 km wide, which is fine for counting flights. The grid is anchored at a fixed
origin, so a square keeps its number between runs.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from comp_prep.routes.settings import Settings

EARTH_RADIUS_M = 6_371_000.0  # the same sphere as comp_prep.geo.geometry
M_PER_DEG_LAT = math.radians(1.0) * EARTH_RADIUS_M
M_PER_DEG_LON_EQUATOR = M_PER_DEG_LAT

Cell = tuple[int, int]  # (column east of the origin, row north of the origin)


@dataclass(frozen=True)
class Grid:
    square_m: float
    origin_lat: float
    origin_lon: float
    m_per_deg_lon: float

    @classmethod
    def from_settings(cls, settings: Settings) -> Grid:
        return cls(
            square_m=settings.square_km * 1000.0,
            origin_lat=settings.origin_lat,
            origin_lon=settings.origin_lon,
            m_per_deg_lon=M_PER_DEG_LON_EQUATOR * math.cos(math.radians(settings.reference_lat)),
        )

    def cell(self, lat: float, lon: float) -> Cell:
        col = math.floor((lon - self.origin_lon) * self.m_per_deg_lon / self.square_m)
        row = math.floor((lat - self.origin_lat) * M_PER_DEG_LAT / self.square_m)
        return col, row

    def cells(self, lats: npt.NDArray[np.float64], lons: npt.NDArray[np.float64]) -> set[Cell]:
        """The cells of many positions (NaN positions are left out)."""
        ok = np.isfinite(lats) & np.isfinite(lons)
        cols = np.floor((lons[ok] - self.origin_lon) * self.m_per_deg_lon / self.square_m)
        rows = np.floor((lats[ok] - self.origin_lat) * M_PER_DEG_LAT / self.square_m)
        return {(int(c), int(r)) for c, r in zip(cols, rows, strict=True)}

    def corners(self, cell: Cell) -> list[tuple[float, float]]:
        """(lat, lon) of the cell's corners, south-west first, anticlockwise."""
        col, row = cell
        lon0 = self.origin_lon + col * self.square_m / self.m_per_deg_lon
        lon1 = self.origin_lon + (col + 1) * self.square_m / self.m_per_deg_lon
        lat0 = self.origin_lat + row * self.square_m / M_PER_DEG_LAT
        lat1 = self.origin_lat + (row + 1) * self.square_m / M_PER_DEG_LAT
        return [(lat0, lon0), (lat0, lon1), (lat1, lon1), (lat1, lon0)]

    def centre(self, cell: Cell) -> tuple[float, float]:
        (lat0, lon0), _, (lat1, lon1), _ = self.corners(cell)
        return (lat0 + lat1) / 2, (lon0 + lon1) / 2
