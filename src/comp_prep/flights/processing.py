"""Process every flight log matched in the catalogue (spec 002)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np

from comp_prep.catalogue.builder import Catalogue, FlightKey, flight_id, flight_span
from comp_prep.catalogue.models import FlightResult
from comp_prep.flights.altitude import Altitude, altitude_msl
from comp_prep.flights.daystats import DatedClimb
from comp_prep.flights.igc import IgcError, read_track
from comp_prep.flights.phases import FlightPhases, flight_window, split_flight


@dataclass(frozen=True)
class FlightResultSummary:
    flight_id: str
    file: str
    key: FlightKey
    scored: bool
    wingspan_m: float | None
    altitude: Altitude
    phases: FlightPhases
    max_alt_m: float
    min_alt_after_release_m: float
    warm_air_offset_m: float | None  # median (GPS - pressure/QNH) in climbs; positive = warm air
    qnh_hpa: float | None = None
    bad_fixes: int = 0

    @property
    def problems(self) -> tuple[str, ...]:
        """Reasons why this flight's numbers may be wrong; such flights stay out of day values."""
        return (*self.altitude.reasons, *self.phases.problems)

    @property
    def notes(self) -> tuple[str, ...]:
        found = list(self.altitude.notes)
        if self.bad_fixes:
            found.append(f"{self.bad_fixes} unreadable position fixes skipped")
        return tuple(found)

    @property
    def reliable(self) -> bool:
        return not self.problems

    @property
    def circling_pct(self) -> float:
        flown = self.phases.landing_s - self.phases.release_s
        flown -= sum(r.end_s - r.start_s for r in self.phases.engine_runs)
        circling = sum(c.duration_s for c in self.phases.climbs)
        return 100.0 * circling / flown if flown > 0 else 0.0

    @property
    def avg_climb_mps(self) -> float | None:
        climbs = [c for c in self.phases.climbs if math.isfinite(c.gain_m)]
        seconds = sum(c.duration_s for c in climbs)
        return sum(c.gain_m for c in climbs) / seconds if seconds else None

    @property
    def avg_glide_ratio(self) -> float | None:
        glides = [g for g in self.phases.glides if math.isfinite(g.height_lost_m)]
        loss = sum(g.height_lost_m for g in glides)
        distance_m = 1000 * sum(g.distance_km for g in glides)
        return distance_m / loss if loss > 0 else None

    @property
    def cruise_kmh(self) -> float | None:
        seconds = sum(g.end_s - g.start_s for g in self.phases.glides)
        km = sum(g.distance_km for g in self.phases.glides)
        return km / seconds * 3600 if seconds else None


@dataclass
class ProcessingRun:
    flights: list[FlightResultSummary] = field(default_factory=list)
    problems: list[tuple[str, str]] = field(default_factory=list)

    def dated_climbs(self) -> list[DatedClimb]:
        """Climbs for the day values: only from flights without problems (uncertain altitude,
        release not found, several flights in one log), so no bad height reaches them."""
        return [
            DatedClimb(f.key.day, c, f.flight_id)
            for f in self.flights
            if f.reliable
            for c in f.phases.climbs
        ]

    def excluded_from_day_values(self) -> list[FlightResultSummary]:
        return [f for f in self.flights if not f.reliable]


def qnh_by_day(catalogue: Catalogue) -> dict[tuple[str, date], float]:
    """QNH from the saved Task pages; if classes disagree on a day, the median is used."""
    values: dict[tuple[str, date], list[float]] = {}
    for detail in catalogue.task_details.values():
        if detail.qnh_hpa is not None:
            values.setdefault((detail.contest_slug, detail.day), []).append(detail.qnh_hpa)
    return {key: float(np.median(v)) for key, v in values.items()}


def process_flights(catalogue: Catalogue, inbox: Path) -> ProcessingRun:
    run = ProcessingRun()
    qnh = qnh_by_day(catalogue)
    flights = catalogue.flights()
    for match in sorted(catalogue.igc_matches, key=lambda m: m.file):
        try:
            summary = _process_one(catalogue, inbox, match.file, match.key, qnh, flights)
        except IgcError as error:
            run.problems.append((match.file, str(error)))
            continue
        except (ValueError, ArithmeticError, IndexError) as error:
            # Boundary: one odd log must not stop the other ~700 (spec 002 AC1). The file is
            # named so the PO can report it; the error type helps to fix the reader.
            run.problems.append((match.file, f"could not be processed ({type(error).__name__})"))
            continue
        if summary is None:
            run.problems.append((match.file, "no flight found in the log (never left the ground?)"))
            continue
        run.flights.append(summary)
    return run


def _process_one(
    catalogue: Catalogue,
    inbox: Path,
    file: str,
    key: FlightKey,
    qnh: dict[tuple[str, date], float],
    flights: dict[FlightKey, list[FlightResult]],
) -> FlightResultSummary | None:
    track = read_track(inbox / file)
    window = flight_window(track)
    day_qnh = qnh.get((key.contest_slug, key.day))
    altitude = altitude_msl(track, day_qnh, window[0] if window else None)
    phases = split_flight(track, altitude.alt_m_msl, altitude.alt_gps_m_msl)
    if phases is None:
        return None
    results = flights.get(key)
    span = flight_span(catalogue, results)[0] if results else None
    after = (track.t_s >= phases.release_s) & (track.t_s <= phases.landing_s)
    heights = altitude.alt_m_msl[after]
    finite = heights[np.isfinite(heights)]
    offsets = [
        c.top_gps_m - c.top_m
        for c in phases.climbs
        if math.isfinite(c.top_gps_m) and math.isfinite(c.top_m)
    ]
    return FlightResultSummary(
        flight_id=flight_id(key),
        file=file,
        key=key,
        scored=results is not None,
        wingspan_m=span,
        altitude=altitude,
        phases=phases,
        max_alt_m=float(finite.max()) if len(finite) else math.nan,
        min_alt_after_release_m=float(finite.min()) if len(finite) else math.nan,
        warm_air_offset_m=float(np.median(offsets)) if offsets else None,
        qnh_hpa=day_qnh,
        bad_fixes=track.bad_fixes,
    )
