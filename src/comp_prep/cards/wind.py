"""The headwind assumed on every glide (spec 004 AC2): a high percentile of past days' wind.

Each day counts once, with its strongest reliable wind at any height and time (winds near the
ground are weaker and would pull the percentile down; review round 1). Without wind data the
minimum is used and :attr:`Headwind.from_data` is False, so every card says so.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import duckdb
import numpy as np

from comp_prep.cards.settings import Settings


@dataclass(frozen=True)
class Headwind:
    kmh: float
    note: str  # where the number comes from, printed on the cards
    from_data: bool = True


def headwind(flights_db: Path, settings: Settings) -> Headwind:
    minimum = settings.wind_minimum_kmh
    if not flights_db.exists():
        return Headwind(
            minimum, f"no wind data yet (run comp-prep flights): {minimum:.0f} km/h", False
        )
    with duckdb.connect(str(flights_db), read_only=True) as con:
        rows = con.execute(
            "SELECT day, max(wind_kmh) FROM day_wind WHERE NOT weak AND isfinite(wind_kmh) "
            "GROUP BY day ORDER BY day"
        ).fetchall()
    winds = [float(r[1]) for r in rows if r[1] is not None and math.isfinite(r[1])]
    if not winds:
        return Headwind(minimum, f"no reliable day wind in the data: {minimum:.0f} km/h", False)
    value = float(np.percentile(winds, settings.wind_percentile))
    used = max(value, minimum)
    return Headwind(
        used,
        f"{settings.wind_percentile:.0f}th percentile of {len(winds)} days' strongest wind = "
        f"{value:.0f} km/h; used {used:.0f} km/h",
    )
