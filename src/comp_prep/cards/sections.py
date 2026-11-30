"""The key crossings, ``sections/sections.csv`` (spec 004, AC1)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from comp_prep.geo.checks import MAX_DISTANCE_FROM_RIETI_M, RIETI_LAT, RIETI_LON
from comp_prep.geo.geometry import distance_m

COLUMNS = ("name", "start_lat", "start_lon", "end_lat", "end_lon", "corridor_km", "notes")


class SectionsError(ValueError):
    """The crossings file cannot be read; the message names the line."""


@dataclass(frozen=True)
class Section:
    """A crossing flown from ``start`` to ``end``; ``corridor_km`` is its full width."""

    line: int
    name: str
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    corridor_km: float
    notes: str

    @property
    def length_m(self) -> float:
        return distance_m(self.start_lat, self.start_lon, self.end_lat, self.end_lon)


def read_sections(path: Path) -> list[Section]:
    if not path.exists():
        raise SectionsError(f"{path} does not exist")
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        raise SectionsError(
            f"{path} is not saved as UTF-8; in Excel choose 'CSV UTF-8' when saving"
        ) from None
    except OSError as error:
        raise SectionsError(f"{path} cannot be read ({error})") from None
    return parse_sections(text)


def parse_sections(text: str) -> list[Section]:
    first = text.replace("\r", "\n").split("\n", 1)[0]
    delimiter = ";" if first.count(";") > first.count(",") else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = list(reader)
    if not rows:
        raise SectionsError("the crossings file is empty")
    header = [h.strip().lower() for h in rows[0]]
    missing = [c for c in COLUMNS[:-1] if c not in header]
    if missing:
        raise SectionsError(f"line 1: column(s) {', '.join(missing)} missing")
    col = {name: header.index(name) for name in header}
    sections: list[Section] = []
    for number, row in enumerate(rows[1:], start=2):
        if not row or all(not cell.strip() for cell in row):
            continue
        sections.append(_section(number, row, col, decimal_comma=delimiter == ";"))
    if not sections:
        raise SectionsError("the crossings file has no crossings")
    names = [s.name.lower() for s in sections]
    for s in sections:
        if names.count(s.name.lower()) > 1:
            raise SectionsError(f"line {s.line}: the name '{s.name}' is used twice")
    return sections


def _section(number: int, row: list[str], col: dict[str, int], *, decimal_comma: bool) -> Section:
    def cell(name: str) -> str:
        index = col.get(name)
        return row[index].strip() if index is not None and index < len(row) else ""

    def num(name: str) -> float:
        text = cell(name).replace(",", ".") if decimal_comma else cell(name)
        try:
            return float(text)
        except ValueError:
            raise SectionsError(f"line {number}: {name} '{cell(name)}' is not a number") from None

    name = cell("name")
    if not name:
        raise SectionsError(f"line {number}: name is empty")
    s = Section(number, name, num("start_lat"), num("start_lon"), num("end_lat"), num("end_lon"),
                num("corridor_km"), cell("notes"))  # fmt: skip
    for lat, lon, which in ((s.start_lat, s.start_lon, "start"), (s.end_lat, s.end_lon, "end")):
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise SectionsError(f"line {number}: {which} point {lat}, {lon} is out of range")
        far_m = distance_m(RIETI_LAT, RIETI_LON, lat, lon)
        if far_m > MAX_DISTANCE_FROM_RIETI_M:
            raise SectionsError(
                f"line {number}: {which} point of '{name}' is {far_m / 1000:.0f} km from Rieti"
            )
    if not 0 < s.corridor_km <= 20:
        raise SectionsError(f"line {number}: corridor_km {s.corridor_km} is not between 0 and 20")
    if s.length_m < 1000:
        raise SectionsError(f"line {number}: '{name}' is shorter than 1 km")
    return s
