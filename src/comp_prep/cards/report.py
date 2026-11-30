"""The printable card page and CSV (spec 004, AC5)."""

from __future__ import annotations

import csv
import html
import io
from pathlib import Path

from comp_prep.cards.card import Card
from comp_prep.cards.settings import Settings
from comp_prep.geo.terrain import ATTRIBUTION

HEADER = ("crossing", "length km", "minimum safe m (GPS MSL)", "critical point km",
          "typical fast m", "top of band m", "flights", "days", "relied-on fields", "headwind kmh",
          "glide ratio", "assumptions", "warnings")  # fmt: skip
FORMULA_START = ("=", "+", "-", "@")


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(FORMULA_START) else text  # no spreadsheet formulas


def _m(value: float | None, missing: str) -> str:
    return missing if value is None else f"{value:.0f}"


def short_assumptions(settings: Settings) -> str:
    """One line printed on every card, so a card cut out for the kneeboard keeps them."""
    return (
        f"LS3 polar, sink +{(settings.sink_factor - 1) * 100:.0f} %; arrival "
        f"{settings.arrival_above_field_m:.0f} m; terrain +{settings.terrain_clearance_m:.0f} m; "
        f"GPS +{settings.gps_margin_m:.0f} m; no lift; GPS height MSL"
    )


def rows(cards: list[Card], settings: Settings) -> list[list[str]]:
    out = []
    for card in cards:
        r, o = card.result, card.observed
        critical = r.critical
        out.append(
            [
                card.name,
                f"{r.section.length_m / 1000:.1f}",
                _m(r.min_safe_m_msl, "NO SAFE GLIDE"),
                "" if critical is None else f"{critical.along_m / 1000:.1f}",
                _m(o.fast_entry_m_msl, "no data"),
                _m(o.band_top_m_msl, "no data"),
                str(o.n_flights),
                str(o.n_days),
                "; ".join(f.name for f in r.fields_relied_on),
                f"{r.headwind_kmh:.0f}",
                f"{r.glide_ratio:.1f}",
                short_assumptions(settings),
                " | ".join(card.warnings),
            ]
        )
    return out


def write_csv(cards: list[Card], settings: Settings, path: Path) -> None:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(HEADER)
    writer.writerows([[_cell(c) for c in row] for row in rows(cards, settings)])
    path.write_bytes(buffer.getvalue().encode("utf-8-sig"))


def _value(value: float | None, weak: bool) -> str:
    if value is None:
        return "no data"
    css = ' class="weak"' if weak else ""
    return f"<span{css}>{value:.0f} m{' (weak)' if weak else ''}</span>"


def _card_html(card: Card, settings: Settings) -> str:
    r, o = card.result, card.observed
    e = html.escape
    min_safe = r.min_safe_m_msl
    critical = r.critical
    where = ""
    if critical is not None and critical.best is not None:
        where = (
            f"highest need {critical.along_m / 1000:.1f} km after the start, to reach "
            f"{e(critical.best.field.name)} ({critical.best.limited_by} decides)"
        )
    fields = ", ".join(
        f"{e(f.name)} ({e(f.basis)}{', ' + e(f.colour) if f.colour else ''})"
        for f in r.fields_relied_on
    )
    parts = [
        '<section class="card">',
        f"<h2>{e(card.name)} <small>{r.section.length_m / 1000:.1f} km</small></h2>",
        '<dl class="numbers">',
        "<dt>Minimum safe</dt>",
        f'<dd class="safe">{"NO SAFE GLIDE" if min_safe is None else f"{min_safe:.0f} m"}</dd>',
        "<dt>Typical fast</dt>",
        f"<dd>{_value(o.fast_entry_m_msl, o.weak)}</dd>",
        "<dt>Top of band</dt>",
        f"<dd>{_value(o.band_top_m_msl, o.weak)}</dd>",
        "</dl>",
        f"<p>{where}</p>" if where else "",
        f"<p>Fields relied on: {fields or 'none'}</p>",
        f"<p>15 m data: {o.n_flights} flights on {o.n_days} days (fastest third used); of "
        f"{o.flights_read} 15 m logs read, {o.near_flights} came into the corridor and "
        f"{o.reverse_crossings} crossed it the other way"
        + (
            "; left out: " + ", ".join(f"{e(k)} {v}" for k, v in sorted(o.excluded.items()))
            if o.excluded
            else ""
        )
        + "</p>",
    ]
    if card.warnings:
        parts.append('<ul class="warnings">')
        parts += [f"<li>{e(w)}</li>" for w in card.warnings]
        parts.append("</ul>")
    parts.append(f'<p class="assumptions">{e(short_assumptions(settings))}</p>')
    if r.section.notes:
        parts.append(f"<p><small>{e(r.section.notes)}</small></p>")
    parts.append("</section>")
    return "\n".join(p for p in parts if p)


def write_html(cards: list[Card], settings: Settings, wind_note: str, path: Path) -> None:
    style = (
        "body{font-family:system-ui,sans-serif;margin:1rem;color:#111}"
        ".card{border:2px solid #111;padding:.6rem .8rem;margin:0 0 1rem;break-inside:avoid}"
        ".card h2{margin:.1rem 0 .4rem}.numbers{display:grid;grid-template-columns:auto 1fr;"
        "gap:.1rem 1rem;font-size:1.4rem;margin:0}.numbers dt{font-weight:600}"
        ".safe{font-weight:800}.warnings li{margin:.15rem 0}.weak{color:#666}"
        ".assumptions{font-size:.8rem;color:#333}"
        "@media print{@page{size:A5;margin:8mm}.card{page-break-inside:avoid}}"
    )
    assumptions = [*settings.lines(), f"Headwind: {wind_note}"]
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        f"<title>Safety-height cards</title><style>{style}</style></head><body>",
        "<h1>Safety-height cards</h1>",
        "<p><strong>All heights: GPS height above sea level, as on your LX9070.</strong> "
        "Minimum safe is calculated, never taken from other pilots' flights.</p>",
        "<h2>Assumptions</h2><ul>",
        *[f"<li>{html.escape(a)}</li>" for a in assumptions],
        "</ul>",
        *[_card_html(c, settings) for c in cards],
        f"<p><small>{html.escape(ATTRIBUTION)}</small></p></body></html>",
    ]
    path.write_text("\n".join(parts), encoding="utf-8")
