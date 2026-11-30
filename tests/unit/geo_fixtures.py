"""Synthetic terrain tiles, waypoint and airspace files for the geo tests (no real data)."""

from __future__ import annotations

import io
from collections.abc import Callable

import numpy as np
import numpy.typing as npt
import tifffile

from comp_prep.geo.terrain import TILE_HOST, TILE_LIST, tile_name

SIZE = 36  # pixels per degree in the synthetic tiles (real tiles: 3600)


def tile_bytes(
    lat_floor: int,
    lon_floor: int,
    heights: npt.NDArray[np.float32] | None = None,
    *,
    corner: tuple[float, float] | None = None,
    compression: str | None = None,
) -> bytes:
    """A GeoTIFF in the Copernicus layout (pixel-is-point, row 0 at the northern edge)."""
    if heights is None:
        heights = np.full((SIZE, SIZE), 400.0, dtype=np.float32)
    lon0, lat0 = corner or (float(lon_floor), float(lat_floor + 1))
    step = 1.0 / SIZE
    geokeys = [1, 1, 0, 3, 1024, 0, 1, 2, 1025, 0, 1, 2, 2048, 0, 1, 4326]
    buffer = io.BytesIO()
    tifffile.imwrite(
        buffer,
        heights,
        compression=compression,
        extratags=[
            (33550, "d", 3, (step, step, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, lon0, lat0, 0.0), False),
            (34735, "H", len(geokeys), geokeys, False),
        ],
    )
    return buffer.getvalue()


def ramp(lat_floor: int) -> npt.NDArray[np.float32]:
    """Height = 1000 m at the northern edge, falling 10 m per row; constant west-east."""
    rows = np.arange(SIZE, dtype=np.float32)[:, None]
    return np.repeat(1000.0 - 10.0 * rows, SIZE, axis=1).astype(np.float32)


class FakeHost:
    """Stands in for the Copernicus bucket; records every URL asked for."""

    def __init__(self, tiles: dict[tuple[int, int], bytes], *, broken: set[str] | None = None):
        self.tiles = {tile_name(*key): data for key, data in tiles.items()}
        # The real list is never empty; one far-away tile stands in for the rest of the world.
        self.listed = set(self.tiles) | (broken or set()) | {tile_name(0, 6)}
        self.broken = broken or set()
        self.calls: list[str] = []

    def __call__(self, url: str, max_bytes: int) -> bytes:
        self.calls.append(url)
        if url == f"{TILE_HOST}/{TILE_LIST}":
            return "\n".join(sorted(self.listed)).encode()
        name = url.rsplit("/", 1)[-1].removesuffix(".tif")
        if name in self.broken:
            raise OSError("connection reset")
        if name not in self.tiles:
            raise OSError("HTTP 404")
        return self.tiles[name]


def failing_fetch(url: str, max_bytes: int) -> bytes:
    raise AssertionError(f"no network access expected, but {url} was requested")


Fetch = Callable[[str, int], bytes]

CUP_HEADER = "name,code,country,lat,lon,elev,style,rwdir,rwlen,freq,desc\n"


def cup(*lines: str) -> str:
    return CUP_HEADER + "\n".join(lines) + "\n"


# Positions inside the synthetic tile N42 E012 (42-43 N, 12-13 E).
HOME = (
    '"HOME",HOME,,4225.782N,01250.934E,391.0m,2,15,800.0m,"122.5",'
    '"Home airfield phone +39 333 1234567"'
)
FIELD = '"FIELD",FIELD,,4230.000N,01230.000E,700.0m,3,90,300.0m,,"X-FIELD"'
TP = '"001TP",001TP,,4240.000N,01240.000E,800.0m,1,,,,"Turnpoint"'

OPENAIR = """* synthetic competition airspace
AC P
AN TEST CTR
AL SFC
AH 4000m AMSL
V X=42:30:00 N 012:30:00 E
DC 2.0

AC B
AN SECTOR B
AL 2900m AMSL
AH 4000m
DP 42:00:00 N 012:00:00 E
DP 42:30:00 N 012:00:00 E
DP 42:30:00 N 012:30:00 E
V X=42:15:00 N 012:15:00 E
V D=+
DB 42:30:00 N 012:30:00 E,42:00:00 N 012:30:00 E
"""
