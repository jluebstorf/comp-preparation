"""The headwind assumed on every glide (spec 004 AC2): a high percentile of past days' wind."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np

from comp_prep.cards.settings import Settings


@dataclass(frozen=True)
class Headwind:
    kmh: float
    note: str  # where the number comes from, printed on the cards


def headwind(flights_db: Path, settings: Settings) -> Headwind:
    minimum = settings.wind_minimum_kmh
    if not flights_db.exists():
        return Headwind(minimum, f"no wind data yet (run comp-prep flights): {minimum:.0f} km/h")
    with duckdb.connect(str(flights_db), read_only=True) as con:
        rows = con.execute("SELECT wind_kmh FROM day_wind WHERE NOT weak").fetchall()
    winds = [float(r[0]) for r in rows if r[0] is not None]
    if not winds:
        return Headwind(minimum, f"no reliable day wind in the data: {minimum:.0f} km/h")
    value = float(np.percentile(winds, settings.wind_percentile))
    used = max(value, minimum)
    return Headwind(
        used,
        f"{settings.wind_percentile:.0f}th percentile of {len(winds)} day-wind values = "
        f"{value:.0f} km/h; used {used:.0f} km/h",
    )
