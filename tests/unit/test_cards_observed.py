"""Observed heights through the key crossings (spec 004, AC3). Synthetic logs only."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import duckdb
import pytest
from igc_fixtures import qnh_to_pressure_altitude

from comp_prep.cards.observed import (
    ALTITUDE_UNCERTAIN,
    DATUM_UNKNOWN,
    LOG_MISSING,
    NO_FLIGHT_DATA,
    NOT_RELIABLE,
    UNREADABLE_LOG,
    Observed,
    observed_crossings,
)
from comp_prep.cards.sections import Section
from comp_prep.flights.store import _SCHEMA
from comp_prep.geo.geometry import bearing_deg, destination, distance_m

GEOID_M = 48.0
START = (42.40, 13.00)
END = destination(*START, 90.0, 20_000.0)
SECTION = Section(2, "Test ridge", *START, *END, 4.0, "")
HOME = (42.40, 12.90)  # 8.2 km west of the start, on the section line extended
BEYOND = destination(*END, 90.0, 3_000.0)
T0 = 12 * 3600
GROUND_S = 60
DAY = date(2026, 8, 15)


def _north(point: tuple[float, float], metres: float) -> tuple[float, float]:
    return destination(*point, 0.0, metres)


@dataclass
class Log:
    """A straight-legged synthetic flight, one fix per second, after a minute on the ground."""

    legs: list[tuple[tuple[float, float], float]]  # (point to fly to, ground speed km/h)
    height_m: float = 1500.0
    sink_mps: float = 0.0
    datum: str = "ELL"  # "ELL", "GEO" (declared) or "" (not stated, ellipsoid recorded)
    pressure_on_ground: bool = True
    fixes: list[tuple[int, float, float, float, bool]] = field(default_factory=list)

    def igc(self) -> str:
        t, pos = T0, HOME
        for _ in range(GROUND_S):
            self.fixes.append((t, *pos, 390.0, self.pressure_on_ground))
            t += 1
        height = self.height_m
        for target, speed_kmh in self.legs:
            step = speed_kmh / 3.6
            while distance_m(*pos, *target) > step:
                pos = destination(*pos, bearing_deg(*pos, *target), step)
                height -= self.sink_mps
                t += 1
                self.fixes.append((t, *pos, height, True))
            pos = target
        lines = ["AXXXTEST:1", "HFDTE150826", "HFGTYGLIDERTYPE:LS3"]
        if self.datum:
            lines.append(f"HFALGALTGPS:{self.datum}")
        for when, lat, lon, alt, pressure_ok in self.fixes:
            hh, mm, ss = when // 3600, when % 3600 // 60, when % 60
            lat_txt = f"{int(lat):02d}{round((lat % 1) * 60_000):05d}N"
            lon_txt = f"{int(lon):03d}{round((lon % 1) * 60_000):05d}E"
            pressure = round(qnh_to_pressure_altitude(alt, 1013.25)) if pressure_ok else 0
            gps = round(alt + (0.0 if self.datum == "GEO" else GEOID_M))
            lines.append(f"B{hh:02d}{mm:02d}{ss:02d}{lat_txt}{lon_txt}A{pressure:05d}{gps:05d}")
        return "\n".join(lines) + "\n"


@dataclass
class Flight:
    flight_id: str
    log: Log | str | None  # None: no file; str: raw file content
    day: date = DAY
    wingspan_m: float = 15.0
    reliable: bool = True
    altitude_uncertain: bool = False
    climbs: list[tuple[float, float]] = field(default_factory=list)  # (start_utc_s, top_gps_m)


def _setup(tmp_path: Path, flights: list[Flight]) -> tuple[Path, Path]:
    inbox = tmp_path / "inbox"
    (inbox / "cim").mkdir(parents=True)
    db = tmp_path / "flights.duckdb"
    with duckdb.connect(str(db)) as con:
        con.execute(_SCHEMA)
        for f in flights:
            file = f"cim/{f.flight_id}.igc"
            if isinstance(f.log, Log):
                (inbox / file).write_text(f.log.igc(), encoding="latin-1")
            elif isinstance(f.log, str):
                (inbox / file).write_text(f.log, encoding="latin-1")
            con.execute(
                "INSERT INTO flights (flight_id, file, day, wingspan_m, reliable, "
                "altitude_uncertain, qnh_hpa) VALUES (?, ?, ?, ?, ?, ?, NULL)",
                [f.flight_id, file, f.day, f.wingspan_m, f.reliable, f.altitude_uncertain],
            )
            for start_s, top in f.climbs:
                con.execute(
                    "INSERT INTO climbs (flight_id, start_utc_s, end_utc_s, top_gps_m) "
                    "VALUES (?, ?, ?, ?)",
                    [f.flight_id, start_s, start_s + 300, top],
                )
    return db, inbox


def _through(
    speed_kmh: float = 150.0,
    *,
    height_m: float = 1500.0,
    sink_mps: float = 0.0,
    datum: str = "ELL",
    pressure_on_ground: bool = True,
) -> Log:
    """Home -> straight through the section along its line -> 3 km beyond the end."""
    return Log([(BEYOND, speed_kmh)], height_m, sink_mps, datum, pressure_on_ground)


def _run(tmp_path: Path, flights: list[Flight]) -> Observed:
    db, inbox = _setup(tmp_path, flights)
    return observed_crossings([SECTION], db, inbox)[SECTION.name]


def test_crossing_is_detected_with_entry_height_speed_and_last_climb_top(tmp_path: Path) -> None:
    # Arrange: 1 m/s sink from 1800 m; the start line is 8.2 km (197 s at 150 km/h) from home.
    to_start_s = distance_m(*HOME, *START) / (150 / 3.6)
    entry_t = T0 + GROUND_S + to_start_s
    climbs = [(T0 + 10, 1111.0), (T0 + 30, 2222.0), (entry_t + 60, 9999.0)]
    flight = Flight("cim|1|AA", _through(150.0, height_m=1800.0, sink_mps=1.0), climbs=climbs)

    # Act
    result = _run(tmp_path, [flight])

    # Assert
    assert result.n_flights == 1 and result.n_days == 1 and result.weak
    crossing = result.crossings[0]
    assert crossing.entry_m_msl == pytest.approx(1800.0 - to_start_s, abs=3.0)
    assert crossing.speed_kmh == pytest.approx(150.0, rel=0.01)
    assert crossing.last_climb_top_m_msl == 2222.0  # the climb after entry does not count
    assert crossing.day == DAY


def test_flight_in_the_wrong_direction_is_ignored(tmp_path: Path) -> None:
    # Out to beyond the end well outside the corridor, then back along the line end -> start.
    log = Log([(_north(HOME, 10_000.0), 150.0), (_north(BEYOND, 10_000.0), 150.0),
               (BEYOND, 150.0), (HOME, 150.0)])  # fmt: skip

    result = _run(tmp_path, [Flight("cim|1|BB", log)])

    assert result.n_flights == 0
    assert result.excluded == {}


def test_first_of_two_crossings_counts(tmp_path: Path) -> None:
    back = _north(BEYOND, 10_000.0)  # return well outside the corridor
    log = Log([(BEYOND, 150.0), (back, 150.0), (_north(HOME, 10_000.0), 150.0), (HOME, 150.0),
               (BEYOND, 100.0)])  # fmt: skip

    result = _run(tmp_path, [Flight("cim|1|CC", log)])

    assert result.n_flights == 1
    assert result.crossings[0].speed_kmh == pytest.approx(150.0, rel=0.01)


def test_flight_leaving_the_corridor_is_not_counted(tmp_path: Path) -> None:
    mid = destination(*START, 90.0, 10_000.0)
    away = _north(destination(*START, 90.0, 12_000.0), 5_000.0)  # 3 min outside
    log = Log([(mid, 150.0), (away, 150.0), (destination(*START, 90.0, 14_000.0), 150.0),
               (BEYOND, 150.0)])  # fmt: skip

    result = _run(tmp_path, [Flight("cim|1|DD", log)])

    assert result.n_flights == 0


def test_short_excursion_outside_the_corridor_still_counts(tmp_path: Path) -> None:
    mid = destination(*START, 90.0, 10_000.0)
    out = _north(destination(*START, 90.0, 11_000.0), 2_400.0)  # ~30 s outside the 2 km half
    log = Log([(mid, 150.0), (out, 150.0), (destination(*START, 90.0, 12_000.0), 150.0),
               (BEYOND, 150.0)])  # fmt: skip

    result = _run(tmp_path, [Flight("cim|1|EE", log)])

    assert result.n_flights == 1


def test_turning_back_behind_the_start_makes_the_later_entry_count(tmp_path: Path) -> None:
    ahead = destination(*START, 90.0, 1_000.0)
    behind = destination(*START, 270.0, 1_000.0)
    log = Log([(ahead, 150.0), (behind, 150.0), (BEYOND, 120.0)])

    result = _run(tmp_path, [Flight("cim|1|FF", log)])

    assert result.crossings[0].speed_kmh == pytest.approx(120.0, rel=0.01)


def test_fastest_third_gives_median_entry_and_band_top(tmp_path: Path) -> None:
    # Hand-checked: 7 flights -> ceil(7/3) = 3 fastest (150, 140, 130 km/h).
    # Their entry heights 1800, 1500, 2100 -> median 1800; climb tops 2300, 2000, 2600 -> 2300.
    plan = [(150, 1800, 2300), (140, 1500, 2000), (130, 2100, 2600),
            (120, 1000, 3000), (110, 1000, 3000), (100, 1000, 3000), (90, 1000, 3000)]  # fmt: skip
    days = [date(2026, 8, d) for d in (10, 11, 12)]
    flights = [
        Flight(
            f"cim|{i}|F{i}",
            _through(speed, height_m=height),
            day=days[i % 3],
            climbs=[(T0 + 30, top)],
        )
        for i, (speed, height, top) in enumerate(plan)
    ]

    result = _run(tmp_path, flights)

    assert result.n_flights == 7 and result.n_days == 3 and not result.weak
    assert result.fast_entry_m_msl == pytest.approx(1800.0, abs=1.0)
    assert result.band_top_m_msl == 2300.0


def test_fewer_than_five_flights_is_weak(tmp_path: Path) -> None:
    flights = [Flight(f"cim|1|W{i}", _through(140.0 + i)) for i in range(4)]

    result = _run(tmp_path, flights)

    assert result.n_flights == 4 and result.weak
    assert result.band_top_m_msl is None  # no climbs known


def test_five_flights_are_not_weak(tmp_path: Path) -> None:
    flights = [Flight(f"cim|1|W{i}", _through(140.0 + i)) for i in range(5)]

    result = _run(tmp_path, flights)

    assert result.n_flights == 5 and not result.weak


def test_exclusions_are_counted_per_reason(tmp_path: Path) -> None:
    flights = [
        Flight("cim|1|OK", _through()),
        Flight("cim|1|NR", _through(), reliable=False),
        Flight("cim|1|AU", _through(), reliable=False, altitude_uncertain=True),
        Flight("cim|1|AV", _through(), reliable=False, altitude_uncertain=True),
        Flight("cim|1|DU", _through(datum="", pressure_on_ground=False)),
        Flight("cim|1|NF", None),
        Flight("cim|1|UL", "this is not an IGC file\n"),
        Flight("cim|1|18", _through(), wingspan_m=18.0),  # other class: not a 15 m flight
        Flight("cim|1|AWAY", Log([(_north(HOME, 20_000.0), 150.0)]), reliable=False),
    ]

    result = _run(tmp_path, flights)

    assert result.n_flights == 1
    assert result.excluded == {
        ALTITUDE_UNCERTAIN: 2,
        DATUM_UNKNOWN: 1,
        LOG_MISSING: 1,
        NOT_RELIABLE: 1,  # the unreliable flight that never came near is not counted
        UNREADABLE_LOG: 1,
    }


@pytest.mark.parametrize(
    ("datum", "pressure_on_ground"),
    [("ELL", True), ("GEO", True), ("", True)],
    ids=["declared-ellipsoid", "declared-geoid", "ellipsoid-found-by-ground-check"],
)
def test_gps_heights_are_metres_above_the_geoid(
    tmp_path: Path, datum: str, pressure_on_ground: bool
) -> None:
    log = _through(height_m=1700.0, datum=datum, pressure_on_ground=pressure_on_ground)

    result = _run(tmp_path, [Flight("cim|1|GG", log)])

    assert result.n_flights == 1
    assert result.crossings[0].entry_m_msl == pytest.approx(1700.0, abs=1.0)


def test_no_flights_database_gives_zero_flights_with_a_marker(tmp_path: Path) -> None:
    result = observed_crossings([SECTION], tmp_path / "missing.duckdb", tmp_path)

    observed = result[SECTION.name]
    assert observed.n_flights == 0 and observed.crossings == []
    assert observed.fast_entry_m_msl is None and observed.band_top_m_msl is None
    assert observed.excluded == {NO_FLIGHT_DATA: 0}


def test_a_bug_while_analysing_a_log_is_counted_with_its_error_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import comp_prep.cards.observed as observed_module

    def broken(*_: object) -> list[object]:
        raise IndexError("bug")

    monkeypatch.setattr(observed_module, "_flight_outcomes", broken)

    result = _run(tmp_path, [Flight("a", _through())])

    assert result.n_flights == 0
    assert result.excluded == {"could not be analysed (IndexError)": 1}


def test_diagnosis_counts_logs_read_flights_near_and_reverse_crossings(tmp_path: Path) -> None:
    reverse = Log([(_north(HOME, 10_000.0), 150.0), (_north(BEYOND, 10_000.0), 150.0),
                   (BEYOND, 150.0), (HOME, 150.0)])  # fmt: skip
    away = Log([(_north(HOME, 10_000.0), 150.0)])  # never near the corridor
    # Parallel to the section, 3 km to the side: inside 0..length along it, but outside the 4 km
    # corridor (2 km each side), so it is not "near".
    beside = Log([(_north(START, 3_000.0), 150.0), (_north(END, 3_000.0), 150.0)])

    flights = [Flight("a", _through()), Flight("b", reverse), Flight("b2", reverse),
               Flight("c", away), Flight("d", beside)]  # fmt: skip
    result = _run(tmp_path, flights)

    # 1 forward and 2 reverse crossings: swapping the direction would give 1 instead of 2.
    assert (result.flights_read, result.near_flights, result.reverse_crossings) == (5, 3, 2)
    assert result.n_flights == 1
