"""``comp-prep cards``: safety-height cards for the key crossings (spec 004)."""

from __future__ import annotations

from pathlib import Path

import duckdb

from comp_prep.cards.airspace import read_zones
from comp_prep.cards.card import make_card
from comp_prep.cards.kml import lines_from_kml, merge_lines, write_kml
from comp_prep.cards.observed import COULD_NOT_ANALYSE, observed_crossings
from comp_prep.cards.polar import Polar, PolarError
from comp_prep.cards.report import write_csv, write_html
from comp_prep.cards.safe_height import section_result
from comp_prep.cards.sections import SectionsError, read_sections
from comp_prep.cards.settings import SettingsError, read_settings
from comp_prep.cards.wind import headwind
from comp_prep.geo.geometry import distance_m
from comp_prep.geo.safety import StaleDatabaseError, landables_for_safety
from comp_prep.geo.terrain import Terrain, tiles_for_box


def run_cards(
    *,
    sections_path: Path,
    settings_path: Path,
    geo_db: Path,
    checked_path: Path,
    flights_db: Path,
    inbox: Path,
    terrain_dir: Path,
    out: Path,
) -> int:
    try:
        settings = read_settings(settings_path)
        sections = read_sections(sections_path)
        polar = Polar.from_points(settings.polar_points, settings.sink_factor)
        fields = landables_for_safety(geo_db, checked_path)
    except (SettingsError, SectionsError, PolarError, StaleDatabaseError) as error:
        print(f"Cannot make the cards: {error}. Old cards were left unchanged.")
        return 2
    except duckdb.Error as error:
        print(
            f"Cannot make the cards: the geo database cannot be read ({type(error).__name__}). "
            "Close other comp-prep runs, or run comp-prep geo again. Old cards were left unchanged."
        )
        return 2
    try:
        wind = headwind(flights_db, settings)
        zones = read_zones(geo_db)
    except duckdb.Error as error:
        print(
            f"Cannot make the cards: a database cannot be read ({type(error).__name__}). It may be "
            "in use by another comp-prep run or from an older version: close other runs, or run "
            "comp-prep geo and comp-prep flights again. Old cards were left unchanged."
        )
        return 2
    try:
        glide = polar.best_glide(wind.kmh)
    except PolarError as error:
        print(f"Cannot make the cards: {error}")
        return 2
    # Terrain for the crossings and every field within reach of them (all inside the area
    # `comp-prep geo` downloaded: the landable fields plus 20 km).
    reach_m = settings.highest_start_m * glide.ratio
    near = [
        f
        for f in fields
        if any(
            distance_m(s.start_lat, s.start_lon, f.lat_deg, f.lon_deg) <= reach_m + s.length_m
            for s in sections
        )
    ]
    lats = [v for s in sections for v in (s.start_lat, s.end_lat)] + [f.lat_deg for f in near]
    lons = [v for s in sections for v in (s.start_lon, s.end_lon)] + [f.lon_deg for f in near]
    terrain = Terrain(terrain_dir)
    tiles = tiles_for_box(min(lats), max(lats), min(lons), max(lons))
    load = terrain.prepare(tiles, offline=True)  # `comp-prep geo` downloads; never here
    observed = observed_crossings(sections, flights_db, inbox)
    cards = []
    for section in sections:
        result = section_result(section, fields, ratio=glide.ratio, headwind_kmh=wind.kmh,
                                terrain=terrain, settings=settings)  # fmt: skip
        cards.append(
            make_card(
                result, observed[section.name], zones, settings, wind_from_data=wind.from_data
            )
        )
    try:
        out.mkdir(parents=True, exist_ok=True)
        write_html(cards, settings, wind.note, out / "cards.html")
        write_csv(cards, settings, out / "cards.csv")
        write_kml(sections, out / "crossings.kml")
    except OSError as error:
        print(f"Could not write the cards to {out} ({error}).")
        return 1
    print("Safety-height cards (GPS height above sea level, as on your LX9070)")
    print(f"  Fields usable for safety heights: {len(fields)}; headwind: {wind.note}; "
          f"glide ratio over the ground {glide.ratio:.1f}")  # fmt: skip
    if not wind.from_data:
        print(f"  WARNING: headwind is only the minimum ({wind.note}); every card says so")
    if load.list_problem:
        print(f"  Terrain tile list: {load.list_problem}")
    analysed = {k: v for o in observed.values() for k, v in o.excluded.items()
                if k.startswith(COULD_NOT_ANALYSE)}  # fmt: skip
    if analysed:
        print(f"  {sum(analysed.values())} flight log(s) could not be analysed "
              f"({', '.join(sorted(analysed))}); please report this message")  # fmt: skip
    if load.failed:
        print(f"  {len(load.failed)} terrain tile(s) missing (glides over them are never used); "
              "run `comp-prep geo` to download them")  # fmt: skip
    for card in cards:
        safe = card.result.min_safe_m_msl
        o = card.observed
        print(f"  {card.name}: minimum safe {'NO SAFE GLIDE' if safe is None else f'{safe:.0f} m'}"
              f"; {len(card.warnings)} warning(s); 15 m flights: {o.n_flights} used, "
              f"{o.near_flights} of {o.flights_read} came into the corridor, "
              f"{o.reverse_crossings} crossed it the other way")  # fmt: skip
    print(f"Cards: {out / 'cards.html'} and {out / 'cards.csv'}; lines for Google Earth: "
          f"{out / 'crossings.kml'}")  # fmt: skip
    unsafe = any(c.result.min_safe_m_msl is None for c in cards)
    incomplete = load.failed or not wind.from_data or analysed
    return 1 if unsafe or incomplete else 0


__all__ = ["run_cards"]


def import_lines(kml_path: Path, sections_path: Path) -> int:
    """Move the crossings to the lines saved in Google Earth (PO, 2026-11-30)."""
    try:
        sections = read_sections(sections_path)
        text, notes = merge_lines(sections, lines_from_kml(kml_path))
    except SectionsError as error:
        print(f"Cannot take the lines from {kml_path}: {error}. The crossings file is unchanged.")
        return 2
    try:
        sections_path.write_text(text, encoding="utf-8")
    except OSError as error:
        print(f"Could not write {sections_path} ({error}).")
        return 1
    print(f"Crossings updated from {kml_path.name}: " + ("; ".join(notes) or "no change"))
    return 0
