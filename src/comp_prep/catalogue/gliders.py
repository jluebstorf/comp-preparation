"""Wingspan of a glider from the type name shown on SoaringSpot.

An explicit span in the name ("JS3 15m", "Ventus cM 17,6m") always wins. Otherwise a small table
of well-known types is used. Types whose span cannot be told from the name (e.g. "Ventus-2c",
which exists as 15 m and 18 m) return ``None`` so the PO classifies them; nothing is guessed.
"""

from __future__ import annotations

import re

_EXPLICIT = re.compile(r"(?<![\d.,])(\d{2}(?:[.,]\d)?)\s*m\b", re.IGNORECASE)

# Checked in order: more specific prefixes first. None = ambiguous from the name alone.
_KNOWN: tuple[tuple[str, float | None], ...] = (
    ("asw20l", None),  # 15 m or 16.6 m with tip extensions
    ("asw20c", None),  # ASW 20 C / CL: can fly with 16.6 m tips
    ("ls8s", None),  # LS8-s: 15 or 18 m
    ("ventus2c", None),
    ("discus2c", None),
    ("asg29", None),
    ("ls10", None),
    ("dg800", None),
    ("lak17", None),
    ("ls3", 15.0),
    ("ls4", 15.0),
    ("ls6", 15.0),
    ("ls8", 15.0),
    ("ls1", 15.0),
    ("asw19", 15.0),
    ("asw20", 15.0),
    ("asw24", 15.0),
    ("asw27", 15.0),
    ("asw28", 15.0),
    ("ventus2a", 15.0),
    ("ventus2b", 15.0),
    ("discus2a", 15.0),
    ("discus2b", 15.0),
    ("discuscs", 15.0),
    ("discusa", 15.0),
    ("discusb", 15.0),
    ("diana2", 15.0),
    ("std cirrus", 15.0),
    ("stdcirrus", 15.0),
    ("pegase", 15.0),
    ("ash26", 18.0),
    ("arcus", 20.0),
    ("duodiscus", 20.0),
    ("janusc", 20.0),
    ("janus", 18.2),
    ("antares18", 18.0),
    ("antares", None),
    ("nimbus4", 26.5),
    ("eta", 30.9),
)
# Names that must match exactly ("Eta" must not catch "Etap").
_EXACT = {"eta"}


def explicit_span_m(glider: str) -> float | None:
    """A span written out in the name ("JS3 15m", "DG 600 17m"), else None."""
    if re.search(r"\d{2}\s*/\s*\d{2}\s*m\b", glider, re.IGNORECASE):
        return None  # "15/18m": the name does not say which span was flown
    spans = _EXPLICIT.findall(glider)
    return float(spans[0].replace(",", ".")) if spans else None


def wingspan_m(glider: str) -> float | None:
    """Return the wingspan in metres, or None if it cannot be told from the type name."""
    if re.search(r"\d{2}\s*/\s*\d{2}\s*m\b", glider, re.IGNORECASE):
        return None
    explicit = explicit_span_m(glider)
    if explicit is not None:
        return explicit
    if re.search(r"\bmini\b", glider, re.IGNORECASE) and "lak 17" in glider.lower():
        return 15.0
    key = re.sub(r"[^a-z0-9]", "", glider.lower())
    for prefix, span in _KNOWN:
        prefix = prefix.replace(" ", "")
        if prefix in _EXACT:
            if key == prefix:
                return span
            continue
        if key.startswith(prefix):
            # A number after the type ("LS 3-17", "ASW 27-18", "LS6-c18") is a span variant.
            return None if re.search(r"\d", key[len(prefix) :]) else span
    return None
