"""One card per crossing: the numbers and the warnings (spec 004, AC2-AC4)."""

from __future__ import annotations

from dataclasses import dataclass

from comp_prep.cards.airspace import Limit, Zone, limits_near_band
from comp_prep.cards.observed import Observed
from comp_prep.cards.safe_height import SectionResult
from comp_prep.cards.settings import Settings
from comp_prep.geo.safety import CHECKED_BY_PO


@dataclass(frozen=True)
class Card:
    result: SectionResult
    observed: Observed
    warnings: list[str]
    airspace: list[Limit]

    @property
    def name(self) -> str:
        return self.result.section.name


def _km(m: float) -> str:
    return f"{m / 1000:.1f} km"


def make_card(
    result: SectionResult,
    observed: Observed,
    zones: list[Zone],
    settings: Settings,
    *,
    wind_from_data: bool = True,
) -> Card:
    warnings: list[str] = []
    if not wind_from_data:
        warnings.append(
            f"Headwind is only the {settings.wind_minimum_kmh:.0f} km/h minimum: no wind data from "
            "past days yet. Run comp-prep flights, then make the cards again."
        )
    if result.terrain_unknown:
        warnings.append(
            "Terrain data is missing for part of this area: some fields were not considered, so "
            "this height may be higher than needed and 'no safe glide' may be wrong. Run "
            "comp-prep geo with internet access, then make the cards again."
        )
    min_safe = result.min_safe_m_msl
    if result.no_safe_glide:
        alongs = [p.along_m for p in result.no_safe_glide]
        warnings.append(
            f"NO SAFE GLIDE from {_km(min(alongs))} to {_km(max(alongs))} after the start: "
            f"no usable field can be reached even from {settings.highest_start_m:.0f} m. "
            "Do not cross there."
        )
    if min_safe is not None:
        below = [c for c in observed.crossings if c.entry_m_msl < min_safe]
        if below:
            lowest = min(c.entry_m_msl for c in below)
            warnings.append(
                f"{len(below)} of {len(observed.crossings)} 15 m pilots entered below the minimum "
                f"safe height (lowest {lowest:.0f} m). They had lift, a better glider or luck; "
                "this card assumes none of these."
            )
    for field in result.fields_relied_on:
        if field.basis != CHECKED_BY_PO:
            warnings.append(f"{field.name}: {field.basis}.")
        if field.colour == "yellow":
            warnings.append(f"{field.name} is Kat B (caution): {field.rating_note}".rstrip(": "))
        # Left off the card: missing runway data (B-036); duplicates the PO resolved (PO 2026-11-30)
        hidden = ("missing", "duplicate (resolved)")
        warnings += [f"{field.name}: {w}" for w in field.warnings if not w.startswith(hidden)]
    with_emergency = result.min_safe_with_emergency_m_msl
    if with_emergency is not None and (min_safe is None or with_emergency < min_safe):
        warnings.append(
            f"Lowest height counting emergency-only (Kat C) fields: {with_emergency:.0f} m. These "
            "fields are for emergencies only, never a plan."
        )
    data_missing = [k for k in observed.excluded if k.startswith(("no flight data", "flight data"))]
    if data_missing:
        warnings.append(f"No fast height or top of band: {data_missing[0]}.")
    elif observed.n_flights == 0:
        warnings.append("No 15 m flights through this crossing: no fast height or top of band.")
    elif observed.weak:
        warnings.append(
            f"Fast height and top of band rest on only {observed.n_flights} flight(s): weak."
        )
    limits: list[Limit] = []
    if min_safe is not None:
        top = max(min_safe, observed.band_top_m_msl or min_safe)
        points = [(p.lat_deg, p.lon_deg) for p in result.points]
        limits = limits_near_band(points, zones, min_safe, top, settings.airspace_warning_m)
        for limit in limits:
            warnings.append(
                f"Airspace {limit.zone} {limit.which} {limit.raw} is near the band. It is a "
                "pressure (QNH/FL) limit; your GPS height reads about 150 m higher in summer."
            )
    return Card(result, observed, warnings, limits)
