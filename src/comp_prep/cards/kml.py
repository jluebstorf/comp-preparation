"""The crossing lines as a Google Earth / SeeYou file (KML), and reading edited lines back.

``write_kml`` writes one line per crossing (start → end) so the PO can see it over the terrain and
drag its ends. ``lines_from_kml`` reads the saved file: every placemark with a line gives a
crossing named after the placemark, from its first to its last point. The file is the PO's own
(saved by Google Earth); it is size-limited and parsed with ``defusedxml`` (no entity expansion,
no external entities).
"""

from __future__ import annotations

import csv
import html
import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass, replace
from pathlib import Path

from defusedxml import ElementTree as SafeET

from comp_prep.cards.sections import COLUMNS, Section, SectionsError, parse_sections

MAX_KML_BYTES = 5_000_000
_NS = "{http://www.opengis.net/kml/2.2}"


@dataclass(frozen=True)
class Line:
    name: str
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float


def write_kml(sections: list[Section], path: Path) -> None:
    placemarks = []
    for s in sections:
        placemarks.append(
            "<Placemark>"
            f"<name>{html.escape(s.name)}</name>"
            f"<description>{html.escape(s.notes)} (corridor {s.corridor_km:g} km; flown from the "
            "first to the last point)</description>"
            "<styleUrl>#crossing</styleUrl>"
            "<LineString><tessellate>1</tessellate><altitudeMode>clampToGround</altitudeMode>"
            f"<coordinates>{s.start_lon:.6f},{s.start_lat:.6f},0 "
            f"{s.end_lon:.6f},{s.end_lat:.6f},0</coordinates>"
            "</LineString></Placemark>"
        )
    path.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        "<name>Key crossings (comp-prep)</name>"
        '<Style id="crossing"><LineStyle><color>ff0000ff</color><width>4</width></LineStyle>'
        "</Style>" + "".join(placemarks) + "</Document></kml>\n",
        encoding="utf-8",
    )


def lines_from_kml(path: Path) -> list[Line]:
    try:
        size = path.stat().st_size
        if size > MAX_KML_BYTES:
            raise SectionsError(f"{path} is larger than {MAX_KML_BYTES // 1_000_000} MB")
        root = SafeET.fromstring(path.read_bytes())
    except OSError as error:
        raise SectionsError(f"{path} cannot be read ({error})") from None
    except (ET.ParseError, ValueError) as error:  # defusedxml raises ValueError subclasses
        raise SectionsError(f"{path} is not a readable KML file ({error})") from None
    lines: list[Line] = []
    for placemark in root.iter(f"{_NS}Placemark"):
        name = (placemark.findtext(f"{_NS}name") or "").strip()
        coords = placemark.find(f".//{_NS}LineString/{_NS}coordinates")
        if coords is None or not coords.text:
            continue
        if not name:
            raise SectionsError(f"{path}: a line has no name")
        points = []
        for chunk in coords.text.split():
            parts = chunk.split(",")
            try:
                points.append((float(parts[1]), float(parts[0])))
            except (IndexError, ValueError):
                raise SectionsError(f"{path}: '{name}' has an unreadable point '{chunk}'") from None
        if len(points) < 2:
            raise SectionsError(f"{path}: '{name}' needs at least two points")
        (a_lat, a_lon), (b_lat, b_lon) = points[0], points[-1]
        lines.append(Line(name, a_lat, a_lon, b_lat, b_lon))
    if not lines:
        raise SectionsError(f"{path} contains no lines")
    return lines


def merge_lines(sections: list[Section], lines: list[Line]) -> tuple[str, list[str]]:
    """The new crossings file text and plain-language notes on what changed.

    A line with a known name moves that crossing (corridor and notes kept); a new name adds a
    crossing with a 3 km corridor; a crossing missing from the file is kept and reported (delete
    it in the crossings file if that is what you want). The result is validated like the file.
    """
    by_name = {s.name.lower(): s for s in sections}
    seen: set[str] = set()
    rows: list[Section] = []
    notes: list[str] = []
    for line in lines:
        key = line.name.lower()
        if key in seen:
            raise SectionsError(f"the line '{line.name}' is in the file twice")
        seen.add(key)
        old = by_name.get(key)
        if old is None:
            rows.append(Section(0, line.name, line.start_lat, line.start_lon, line.end_lat,
                                line.end_lon, 3.0, "Added from Google Earth"))  # fmt: skip
            notes.append(f"added '{line.name}'")
            continue
        new = replace(old, start_lat=line.start_lat, start_lon=line.start_lon,
                      end_lat=line.end_lat, end_lon=line.end_lon)  # fmt: skip
        if new != old:
            notes.append(f"moved '{line.name}'")
        rows.append(new)
    for s in sections:
        if s.name.lower() not in seen:
            rows.append(s)
            notes.append(f"kept '{s.name}' (not in the file; delete it in the crossings file)")
    text = render_sections(rows)
    parse_sections(text)  # same checks as the file: positions, length, names
    return text, notes


def render_sections(sections: list[Section]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for s in sections:
        writer.writerow([s.name, f"{s.start_lat:.6f}", f"{s.start_lon:.6f}", f"{s.end_lat:.6f}",
                         f"{s.end_lon:.6f}", f"{s.corridor_km:g}", s.notes])  # fmt: skip
    return out.getvalue()
