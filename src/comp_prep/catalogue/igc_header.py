"""Read only what is needed to match an IGC file to its flight: the date, glider type and
competition number from the header, and the date/CN encoded in SoaringSpot's file name.

The pilot name line in the header is never read into memory as a field and never stored.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

# SoaringSpot names files like "68F_LEO.igc": year digit, month (1-9, A-C), day (1-9, A-V), CN.
# Upload tools may add a prefix before it, so the pattern is anchored at the end only.
_NAME = re.compile(r"(?P<y>\d)(?P<m>[1-9A-C])(?P<d>[1-9A-V])_(?P<cn>[A-Za-z0-9]+)\.igc$", re.I)
_DATE = re.compile(r"^HFDTE(?:DATE:)?(\d{2})(\d{2})(\d{2})")
_MAX_HEADER_LINES = 400
_MAX_LINE_CHARS = 4096


@dataclass(frozen=True)
class IgcHeader:
    flight_date: date | None
    glider_type: str
    competition_id: str


@dataclass(frozen=True)
class IgcName:
    year_digit: int
    month: int
    day: int
    cn: str

    def to_date(self, contest_year: int) -> date | None:
        """The name only holds the last digit of the year; it must agree with the contest."""
        if contest_year % 10 != self.year_digit:
            return None
        try:
            return date(contest_year, self.month, self.day)
        except ValueError:
            return None


def _base36(char: str) -> int:
    return int(char, 36)


def parse_igc_name(file_name: str) -> IgcName | None:
    match = _NAME.search(file_name)
    if match is None:
        return None
    return IgcName(int(match["y"]), _base36(match["m"]), _base36(match["d"]), match["cn"].upper())


def _value(line: str) -> str:
    return line.split(":", 1)[1].strip() if ":" in line else ""


def read_igc_header(path: Path) -> IgcHeader:
    """Read the H records at the top of the file. Raises ValueError if it is not an IGC file."""
    flight_date: date | None = None
    glider = ""
    cid = ""
    with path.open("r", encoding="latin-1", newline=None) as handle:
        first = handle.readline(_MAX_LINE_CHARS)
        if not first.startswith("A"):
            raise ValueError("does not start with an IGC 'A' record, so it is not an IGC file")
        for _ in range(_MAX_HEADER_LINES):
            raw = handle.readline(_MAX_LINE_CHARS)
            if not raw:
                break
            line = raw.strip()
            if line.startswith("B"):
                break
            if match := _DATE.match(line):
                day, month, year = (int(g) for g in match.groups())
                try:
                    flight_date = date(2000 + year, month, day)
                except ValueError as error:
                    raise ValueError("the flight date in the header is invalid") from error
            elif line.startswith("HFGTY"):
                glider = _value(line)
            elif line.startswith("HFCID"):
                cid = _value(line)
    return IgcHeader(flight_date, glider, cid.upper())
