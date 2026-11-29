"""Copernicus DEM GLO-30 terrain heights (metres above sea level, EGM2008 geoid).

Tiles are 1-degree Cloud-Optimised GeoTIFFs from the official public Copernicus bucket. They are
downloaded once into ``data/terrain/`` and reused offline. The bucket's ``tileList.txt`` says which
tiles exist: a tile not in the list is open sea (height 0). A tile that is listed but cannot be
downloaded or read is "failed": positions in it have an unknown height, never a guessed one.

Note: GLO-30 is a surface model; it includes trees and buildings (up to ~20-30 m in forests).

© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018 provided under COPERNICUS by
the European Union and ESA; all rights reserved.
"""

from __future__ import annotations

import math
import time
import urllib.request
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt
import tifffile

TILE_HOST = "https://copernicus-dem-30m.s3.amazonaws.com"
TILE_LIST = "tileList.txt"
MAX_TILE_BYTES = 200_000_000
MAX_LIST_BYTES = 5_000_000
DOWNLOAD_PAUSE_S = 1.0
TIMEOUT_S = 120
_CACHE_TILES = 4
ATTRIBUTION = (
    "Terrain: Copernicus DEM GLO-30, © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH "
    "2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved."
)

Fetch = Callable[[str, int], bytes]


class TerrainError(ValueError):
    """A tile is not a valid elevation raster for its position."""


def tile_name(lat_floor: int, lon_floor: int) -> str:
    ns = "N" if lat_floor >= 0 else "S"
    ew = "E" if lon_floor >= 0 else "W"
    return f"Copernicus_DSM_COG_10_{ns}{abs(lat_floor):02d}_00_{ew}{abs(lon_floor):03d}_00_DEM"


def tiles_for_box(
    lat_min: float, lat_max: float, lon_min: float, lon_max: float
) -> list[tuple[int, int]]:
    return [
        (lat, lon)
        for lat in range(math.floor(lat_min), math.floor(lat_max) + 1)
        for lon in range(math.floor(lon_min), math.floor(lon_max) + 1)
    ]


def fetch_https(url: str, max_bytes: int) -> bytes:
    if not url.startswith(TILE_HOST + "/"):
        raise ValueError(f"refusing to download from outside {TILE_HOST}")
    # S310: the scheme and host are checked above (fixed https host only).
    request = urllib.request.Request(url, headers={"User-Agent": "comp-prep terrain loader"})  # noqa: S310
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
        data: bytes = response.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise ValueError(f"download larger than {max_bytes} bytes")
    return data


@dataclass
class _Tile:
    heights: npt.NDArray[np.float32]
    top_lat: float  # latitude of the centre of row 0
    left_lon: float  # longitude of the centre of column 0
    step_lat: float
    step_lon: float


@dataclass
class TerrainLoad:
    loaded: list[str] = field(default_factory=list)
    sea: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)  # tile name → reason
    downloaded: list[str] = field(default_factory=list)


def read_tile(path: Path, lat_floor: int, lon_floor: int) -> _Tile:
    """Read one tile and check that it really covers its 1° square."""
    try:
        with tifffile.TiffFile(path) as tif:
            page = tif.pages[0]
            assert isinstance(page, tifffile.TiffPage)  # noqa: S101 (type narrowing only)
            scale = page.tags.get("ModelPixelScaleTag")
            tie = page.tags.get("ModelTiepointTag")
            keys = page.tags.get("GeoKeyDirectoryTag")
            if scale is None or tie is None or keys is None:
                raise TerrainError(f"{path.name} has no geographic position tags")
            heights = np.asarray(page.asarray(), dtype=np.float32)
            key_values = [int(v) for v in keys.value]
            step_lon, step_lat = float(scale.value[0]), float(scale.value[1])
            corner_lon, corner_lat = float(tie.value[3]), float(tie.value[4])
    except (OSError, ValueError, KeyError, IndexError) as error:
        if isinstance(error, TerrainError):
            raise
        raise TerrainError(f"{path.name} cannot be read as an elevation raster ({error})") from None
    pixel_is_point = _geokey(key_values, 1025) == 2
    half_lon, half_lat = (0.0, 0.0) if pixel_is_point else (step_lon / 2, step_lat / 2)
    rows, cols = heights.shape
    covers_lat = rows * step_lat
    covers_lon = cols * step_lon
    if (
        abs(corner_lat - (lat_floor + 1)) > step_lat
        or abs(corner_lon - lon_floor) > step_lon
        or abs(covers_lat - 1) > 2 * step_lat
        or abs(covers_lon - 1) > 2 * step_lon
    ):
        raise TerrainError(f"{path.name} does not cover {tile_name(lat_floor, lon_floor)}")
    finite = heights[np.isfinite(heights)]
    if finite.size < heights.size or (finite.size and (finite.min() < -500 or finite.max() > 9000)):
        raise TerrainError(f"{path.name} has missing or impossible heights")
    return _Tile(heights, corner_lat - half_lat, corner_lon + half_lon, step_lat, step_lon)


def _geokey(values: list[int], key: int) -> int | None:
    for i in range(4, len(values) - 3, 4):
        if values[i] == key and values[i + 1] == 0:
            return values[i + 3]
    return None


class Terrain:
    """Terrain heights from the tiles in ``folder``. Call :meth:`prepare` first."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self._sea: set[tuple[int, int]] = set()
        self._ready: set[tuple[int, int]] = set()
        self._cache: OrderedDict[tuple[int, int], _Tile] = OrderedDict()

    def _path(self, lat: int, lon: int) -> Path:
        return self.folder / f"{tile_name(lat, lon)}.tif"

    def prepare(
        self,
        tiles: Iterable[tuple[int, int]],
        *,
        offline: bool,
        fetch: Fetch = fetch_https,
        pause_s: float = DOWNLOAD_PAUSE_S,
    ) -> TerrainLoad:
        """Make sure the tiles are on disk (downloading missing ones unless offline)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        load = TerrainLoad()
        existing = self._tile_list(offline=offline, fetch=fetch)
        first_download = True
        for lat, lon in sorted(set(tiles)):
            name = tile_name(lat, lon)
            path = self._path(lat, lon)
            if existing is not None and name not in existing:
                self._sea.add((lat, lon))
                load.sea.append(name)
                continue
            if not path.exists():
                if offline:
                    load.failed[name] = "not downloaded yet (offline run)"
                    continue
                if existing is None:
                    load.failed[name] = "tile list could not be loaded"
                    continue
                if not first_download:
                    time.sleep(pause_s)
                first_download = False
                try:
                    self._download(name, path, fetch)
                except (OSError, ValueError) as error:
                    load.failed[name] = f"download failed ({error})"
                    continue
                load.downloaded.append(name)
            try:
                read_tile(path, lat, lon)  # validates; cached on first real use
            except TerrainError as error:
                load.failed[name] = str(error)
                continue
            self._ready.add((lat, lon))
            load.loaded.append(name)
        return load

    def _tile_list(self, *, offline: bool, fetch: Fetch) -> set[str] | None:
        path = self.folder / TILE_LIST
        if not path.exists() and not offline:
            try:
                data = fetch(f"{TILE_HOST}/{TILE_LIST}", MAX_LIST_BYTES)
            except (OSError, ValueError):
                return None
            names = data.decode("ascii", errors="replace").split()
            if not names or not all(n.startswith("Copernicus_DSM_COG_10_") for n in names):
                return None
            path.write_text("\n".join(names) + "\n", encoding="ascii")
        if not path.exists():
            return None
        return set(path.read_text(encoding="ascii").split())

    def _download(self, name: str, path: Path, fetch: Fetch) -> None:
        data = fetch(f"{TILE_HOST}/{name}/{name}.tif", MAX_TILE_BYTES)
        part = path.with_suffix(".part")
        part.write_bytes(data)
        try:
            read_tile(part, *_floors(name))
        except TerrainError:
            part.unlink()
            raise
        part.replace(path)

    def is_sea(self, lat: float, lon: float) -> bool | None:
        """True on open sea, False on land, None when unknown."""
        key = (math.floor(lat), math.floor(lon))
        if key in self._sea:
            return True
        tile = self._tile(key)
        if tile is None:
            return None
        window = _window(tile, lat, lon)
        return bool(np.all(window <= 0.0))

    def height_m(self, lat: float, lon: float) -> float | None:
        """Terrain height (m above sea level), bilinear between grid points; None = unknown."""
        key = (math.floor(lat), math.floor(lon))
        if key in self._sea:
            return 0.0
        tile = self._tile(key)
        if tile is None:
            return None
        r = (tile.top_lat - lat) / tile.step_lat
        c = (lon - tile.left_lon) / tile.step_lon
        rows, cols = tile.heights.shape
        r = min(max(r, 0.0), rows - 1.0)
        c = min(max(c, 0.0), cols - 1.0)
        r0, c0 = min(int(r), rows - 2), min(int(c), cols - 2)
        fr, fc = r - r0, c - c0
        h = tile.heights
        top = h[r0, c0] * (1 - fc) + h[r0, c0 + 1] * fc
        bottom = h[r0 + 1, c0] * (1 - fc) + h[r0 + 1, c0 + 1] * fc
        return float(top * (1 - fr) + bottom * fr)

    def _tile(self, key: tuple[int, int]) -> _Tile | None:
        if key not in self._ready:
            return None
        tile = self._cache.get(key)
        if tile is None:
            tile = read_tile(self._path(*key), *key)
            self._cache[key] = tile
            while len(self._cache) > _CACHE_TILES:
                self._cache.popitem(last=False)
        self._cache.move_to_end(key)
        return tile


def _window(tile: _Tile, lat: float, lon: float) -> npt.NDArray[np.float32]:
    rows, cols = tile.heights.shape
    r = int(min(max((tile.top_lat - lat) / tile.step_lat, 0), rows - 2))
    c = int(min(max((lon - tile.left_lon) / tile.step_lon, 0), cols - 2))
    return tile.heights[r : r + 2, c : c + 2]


def _floors(name: str) -> tuple[int, int]:
    parts = name.split("_")
    lat = int(parts[4][1:]) * (1 if parts[4][0] == "N" else -1)
    lon = int(parts[6][1:]) * (1 if parts[6][0] == "E" else -1)
    return lat, lon
