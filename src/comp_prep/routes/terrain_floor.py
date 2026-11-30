"""The valley floor: the lowest ground within a radius of a position (spec 005, AC3 low saves).

Height above the ground directly below is misleading in the mountains: a glider working a ridge
is close to the slope beside it but far above the valley it would land in (PO, 2026-11-30). The
valley floor is sampled on rings every ``RING_STEP_M`` and ``BEARING_STEP_DEG`` around the point.
The terrain model is a surface model (trees, buildings), so the floor may be a few metres too
high in a forest; this only affects which events count as low saves, never a safety height.
"""

from __future__ import annotations

import math
from typing import Protocol

import numpy as np
import numpy.typing as npt

from comp_prep.routes.grid import M_PER_DEG_LAT, M_PER_DEG_LON_EQUATOR

RING_STEP_M = 250.0
BEARING_STEP_DEG = 15

FloatArray = npt.NDArray[np.float64]


class HeightModel(Protocol):
    def heights_m(self, lats: FloatArray, lons: FloatArray) -> FloatArray: ...


def valley_floor_m(
    terrain: HeightModel, lats: FloatArray, lons: FloatArray, radius_m: float
) -> FloatArray:
    """Lowest terrain height within ``radius_m`` of each point; NaN if any sample is unknown
    (a missing tile could hide the lowest ground)."""
    floor = terrain.heights_m(lats, lons)
    unknown = np.isnan(floor)
    rings = max(1, math.ceil(radius_m / RING_STEP_M))
    m_per_deg_lon = M_PER_DEG_LON_EQUATOR * np.cos(np.radians(lats))
    for ring in range(1, rings + 1):
        distance = min(radius_m, ring * RING_STEP_M)
        for bearing in range(0, 360, BEARING_STEP_DEG):
            north = distance * math.cos(math.radians(bearing))
            east = distance * math.sin(math.radians(bearing))
            heights = terrain.heights_m(lats + north / M_PER_DEG_LAT, lons + east / m_per_deg_lon)
            unknown |= np.isnan(heights)
            floor = np.fmin(floor, heights)
    floor[unknown] = np.nan
    return floor
