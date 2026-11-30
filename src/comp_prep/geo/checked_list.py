"""The PO's list of checked landable fields, ``landables/checked.csv`` (spec 003, AC5).

The PO owns ``checked`` (yes / no / re-check / unusable; "no" = not checked yet, "unusable" =
the PO vetoes the field, ADR-0010), ``checked_on`` and ``notes``; the tool never
overwrites them, except that a checked field the organisers have moved (> 100 m) or whose stated
elevation changed (> 20 m) goes back to ``re-check``. The other columns are copied from the
organisers' file. While a field is ``yes`` its position and elevation stay as the PO checked them,
so that later changes by the organisers are noticed. A malformed list stops the run with the line
number; nothing is guessed.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from comp_prep.geo.cup import Waypoint
from comp_prep.geo.geometry import distance_m

COLUMNS = (
    "name",
    "code",
    "type",
    "latitude",
    "longitude",
    "elevation_m",
    "runway_dir_deg",
    "runway_length_m",
    "phone",
    "checked",
    "checked_on",
    "notes",
    "status",
)
_REQUIRED = ("name", "code", "latitude", "longitude", "elevation_m", "checked")
CHECKED_VALUES = ("yes", "no", "re-check", "unusable")
UNUSABLE = "unusable"
MOVED_LIMIT_M = 100.0
ELEVATION_LIMIT_M = 20.0
GONE = "not in organisers' file"
MAX_FILE_BYTES = 2_000_000


class CheckedListError(ValueError):
    """The checked list cannot be read; the message names the line."""


@dataclass(frozen=True)
class Entry:
    name: str
    code: str
    type: str
    lat_deg: float
    lon_deg: float
    elevation_m: float | None
    runway_dir_deg: int | None
    runway_length_m: float | None
    phone: str
    checked: str
    checked_on: str
    notes: str
    status: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.name, self.code)


@dataclass(frozen=True)
class MergeResult:
    entries: list[Entry]
    added: list[str]
    rechecks: list[tuple[str, str]]  # (name, reason)
    gone: list[str]


def read_checked_list(path: Path) -> list[Entry]:
    if not path.exists():
        return []
    if path.stat().st_size == 0:
        # A failed save must not silently reset every field to "no".
        raise CheckedListError(f"{path} is empty; restore it from git (git checkout -- {path})")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise CheckedListError(f"{path} is larger than {MAX_FILE_BYTES} bytes")
    return parse_checked_list(path.read_bytes().decode("utf-8-sig", errors="strict"))


def parse_checked_list(text: str) -> list[Entry]:
    first = text.replace("\r", "\n").split("\n", 1)[0]
    # Excel with German settings saves with ';' and decimal commas.
    delimiter = ";" if first.count(";") > first.count(",") else ","
    # newline="": the csv module itself handles \n, \r\n and the old Mac \r line endings.
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows: list[tuple[int, list[str]]] = []
    start = 1
    try:
        for row in reader:  # a notes cell typed with Alt+Enter spans several file lines
            rows.append((start, row))
            start = reader.line_num + 1
    except csv.Error as error:
        raise CheckedListError(f"line {reader.line_num}: {error}") from None
    if not rows:
        raise CheckedListError("the checked list has no header line")
    header = [h.strip().lower() for h in rows[0][1]]
    missing = [c for c in _REQUIRED if c not in header]
    if missing:
        raise CheckedListError(f"line 1: column(s) {', '.join(missing)} missing")
    col = {name: header.index(name) for name in header}
    entries: list[Entry] = []
    seen: dict[tuple[str, str], int] = {}
    for number, row in rows[1:]:
        if not row or all(not cell.strip() for cell in row):
            continue
        entry = _entry(number, row, col, decimal_comma=delimiter == ";")
        if entry.key in seen:
            raise CheckedListError(
                f"line {number}: '{entry.name}' ({entry.code}) is already on line {seen[entry.key]}"
            )
        seen[entry.key] = number
        entries.append(entry)
    return entries


def _entry(number: int, row: list[str], col: dict[str, int], *, decimal_comma: bool) -> Entry:
    def cell(name: str) -> str:
        index = col.get(name)
        return row[index].strip() if index is not None and index < len(row) else ""

    def num(name: str, *, required: bool) -> float | None:
        text = cell(name)
        if decimal_comma:
            text = text.replace(",", ".")
        if not text:
            if required:
                raise CheckedListError(f"line {number}: {name} is empty")
            return None
        try:
            return float(text)
        except ValueError:
            raise CheckedListError(
                f"line {number}: {name} '{cell(name)}' is not a number"
            ) from None

    name = cell("name")
    if not name:
        raise CheckedListError(f"line {number}: name is empty")
    checked = cell("checked").lower()
    if checked not in CHECKED_VALUES:
        raise CheckedListError(
            f"line {number}: checked is '{cell('checked')}' for '{name}'; "
            "write yes, no, re-check or unusable"
        )
    lat, lon = num("latitude", required=True), num("longitude", required=True)
    assert lat is not None and lon is not None  # noqa: S101 (required=True never returns None)
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise CheckedListError(f"line {number}: position {lat}, {lon} is out of range")
    runway_dir = num("runway_dir_deg", required=False)
    return Entry(
        name=name,
        code=cell("code"),
        type=cell("type"),
        lat_deg=lat,
        lon_deg=lon,
        elevation_m=num("elevation_m", required=False),
        runway_dir_deg=None if runway_dir is None else round(runway_dir),
        runway_length_m=num("runway_length_m", required=False),
        phone=cell("phone"),
        checked=checked,
        checked_on=cell("checked_on"),
        notes=cell("notes"),
        status=cell("status"),
    )


def _from_waypoint(wp: Waypoint) -> Entry:
    return Entry(
        name=wp.name,
        code=wp.code,
        type=wp.kind,
        lat_deg=round(wp.lat_deg, 6),
        lon_deg=round(wp.lon_deg, 6),
        elevation_m=None if wp.elevation_m is None else round(wp.elevation_m),
        runway_dir_deg=wp.runway_dir_deg,
        runway_length_m=None if wp.runway_length_m is None else round(wp.runway_length_m),
        phone=" / ".join(wp.phones),
        checked="no",
        checked_on="",
        notes="",
        status="",
    )


def _change_reason(old: Entry, new: Entry) -> str | None:
    moved_m = distance_m(old.lat_deg, old.lon_deg, new.lat_deg, new.lon_deg)
    if moved_m > MOVED_LIMIT_M:
        return f"organisers moved it by {moved_m:.0f} m since it was checked"
    if (old.elevation_m is None) != (new.elevation_m is None):
        return "organisers' elevation added or removed since it was checked"
    if (
        old.elevation_m is not None
        and new.elevation_m is not None
        and abs(old.elevation_m - new.elevation_m) > ELEVATION_LIMIT_M
    ):
        return (
            f"organisers changed the elevation from {old.elevation_m:.0f} m to "
            f"{new.elevation_m:.0f} m since it was checked"
        )
    return None


def merge(existing: list[Entry], landables: Iterable[Waypoint]) -> MergeResult:
    by_key = {e.key: e for e in existing}
    merged: list[Entry] = []
    added: list[str] = []
    rechecks: list[tuple[str, str]] = []
    used: set[tuple[str, str]] = set()
    for wp in landables:
        fresh = _from_waypoint(wp)
        if fresh.key in used:
            continue  # same name and code twice: both are flagged as duplicates by the checks
        used.add(fresh.key)
        old = by_key.get(fresh.key)
        if old is None:
            merged.append(fresh)
            added.append(fresh.name)
            continue
        keep = replace(fresh, checked=old.checked, checked_on=old.checked_on, notes=old.notes)
        if old.checked == "yes":
            reason = _change_reason(old, fresh)
            if reason is None:
                # Position and elevation stay as the PO checked them.
                keep = replace(
                    keep, lat_deg=old.lat_deg, lon_deg=old.lon_deg, elevation_m=old.elevation_m
                )
            else:
                keep = replace(keep, checked="re-check", status=reason)
                rechecks.append((fresh.name, reason))
        elif old.checked == "re-check":
            keep = replace(keep, status=old.status if old.status != GONE else "")
        merged.append(keep)
    gone = [replace(e, status=GONE) for e in existing if e.key not in used]
    return MergeResult(merged + gone, added, rechecks, [e.name for e in gone])


def _fmt(value: float | None, digits: int = 0) -> str:
    if value is None:
        return ""
    return f"{value:.{digits}f}"


def render(entries: list[Entry]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for e in entries:
        writer.writerow(
            [
                e.name,
                e.code,
                e.type,
                _fmt(e.lat_deg, 6),
                _fmt(e.lon_deg, 6),
                _fmt(e.elevation_m),
                "" if e.runway_dir_deg is None else str(e.runway_dir_deg),
                _fmt(e.runway_length_m),
                e.phone,
                e.checked,
                e.checked_on,
                e.notes,
                e.status,
            ]
        )
    return out.getvalue()


def write_checked_list(path: Path, entries: list[Entry]) -> bool:
    """Write the list (UTF-8 with BOM so Excel shows accents). Returns True if it changed."""
    data = render(entries).encode("utf-8-sig")
    if path.exists() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)
    return True
