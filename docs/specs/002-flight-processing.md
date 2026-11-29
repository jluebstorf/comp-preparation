# Spec 002 · Flight processing: climbs, glides, wind and cloudbase

- **Backlog item**: B-005
- **Status**: Draft (2026-11-29), waiting for PO confirmation
- **Size**: L

## Summary (plain language)
One command reads every matched flight log and splits each flight into **climbs** (circling in a
thermal) and **glides** (straight flight between them). For each climb it stores where, when, how
high and how strong; for each glide how far, how much height was lost and the glide ratio. From
all flights of a day it estimates the **wind** (from how circles drift) and the **highest climb
tops** (a lower bound for cloudbase) by time of day. A comparison page lets the PO check a few
flights against SeeYou. This is the base for the hotspot map (B-008), the safety heights (B-006)
and the comparison with top pilots (B-013/B-014).

## User stories
- As the pilot, I want each flight broken into climbs and glides, so that later analyses can ask
  "where and when did the lift work, and how high did people cross each section".
- As the pilot, I want the day's wind and climb tops estimated from the flights themselves, so
  that I know the real conditions in the mountains, not only a coarse forecast grid.
- As the pilot, I want to check the tool's numbers against SeeYou for flights I know, so that I
  can trust them before anything is built on top.

## Acceptance criteria
1. **AC1 – Read flight logs**
   Given the flight logs matched in the catalogue (spec 001)
   When I run `comp-prep flights`
   Then each log's fixes (time, position, pressure altitude, GPS altitude, engine noise / engine
   sensor where recorded) are read; a log that cannot be read is listed by name with a reason and
   the rest is still processed.
2. **AC2 – Altitude in metres above sea level**
   Given the day's QNH from the saved Task page
   When altitudes are computed
   Then pressure altitude corrected with that QNH is used (m MSL), and GPS altitude (corrected for
   the ellipsoid where the logger says so) is used as a cross-check. A flight whose two altitudes
   disagree by more than 100 m for most of the flight, or that has no QNH for its day, is flagged
   with the reason and its altitudes are marked "uncertain". No altitude is silently guessed.
3. **AC3 – Engine runs excluded**
   Given a motor glider whose log records engine noise (ENL) or an engine sensor (MOP)
   When the engine was running
   Then that part of the flight is excluded from climbs and glides and the flight is flagged
   "engine used" with the time and height of each engine run.
4. **AC4 – Climbs and glides**
   When a flight is processed
   Then the time between release and landing is split into climbs (sustained circling) and glides
   (straight flight); each climb stores start/end time, centre position, base and top height
   (m MSL), height gained, average climb rate (m/s) and duration; each glide stores start/end
   position and time, distance (km), height lost, glide ratio and average ground speed (km/h).
5. **AC5 – Flight summary**
   For each flight: time circling (%), average climb rate, average glide ratio, average cruise
   speed, highest and lowest height after release, number of climbs, and the flags from AC2/AC3.
6. **AC6 – Wind per day**
   Given several climbs on one day
   When the wind is estimated from the drift of the circles
   Then the day gets wind direction and speed per 500 m height band and per 2-hour window, each
   with the number of climbs behind it; a value from fewer than 3 climbs is marked as weak.
7. **AC7 – Climb tops per day**
   Then the day gets the highest climb tops per 2-hour window (median and top 10 % of climb tops,
   with the number of climbs), labelled "climb tops (lower bound for cloudbase)", never as
   "cloudbase".
8. **AC8 – Check against SeeYou**
   When I run `comp-prep flights --compare <flight file>...`
   Then a local page shows for each chosen flight: number of climbs, average climb rate, time
   circling, average glide ratio and average cruise speed, side by side with empty columns for the
   SeeYou values, so I can type them in or compare by eye. The PO checks 2–3 known flights;
   expected agreement: average climb within 0.3 m/s, time circling within 5 percentage points.
9. **AC9 – Safe re-runs, private, offline**
   Re-running replaces the previous results (no duplicates); everything is written only under
   `data/` (never into git); no pilot names in console output; no network access.

## Out of scope
- Height above ground, terrain and landables (B-004); lowest point above ground comes later.
- Hotspot map (B-008), safety heights (B-006), comparisons between pilots (B-013/B-014).
- Downloading more flights; other classes' flights (PO adds them later if needed; climbs and
  wind are glider-independent, performance numbers carry the flight's wingspan).

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Security | low | Local files only; hostile files reported, size limits as in spec 001 |
| Privacy & data | low | Results keyed by flight id (competition, day, CN); stored only under `data/` |
| Cost | none | €0 |
| Reliability | yes | Second-worst outcome (bad data → wrong conclusions): altitude cross-check, engine runs excluded, sample sizes on every day value, uncertain values flagged, SeeYou check before use |
| Performance & scale | low | ~700 flights × ~15 000 fixes; seconds to a few minutes on the Mac |
| Legal & compliance | none | |
| UX & scope | low | Command line + one comparison page |
| Irreversibility | low | Results are rebuilt from the logs on every run |

## Decisions
- PO, 2026-11-29: all classes would be fine for climbs/wind, but start with the flights already
  downloaded; the agent says when more classes are needed. Pressure altitude + QNH as primary,
  GPS as cross-check. Engine runs excluded. SeeYou comparison on 2–3 known flights.
- Agent (internal): own IGC reader (the format is simple and we need full control over bad
  records) plus `numpy` for the vector maths; circling detected from sustained turn rate.

## Open questions
- Exact thresholds (turn rate, minimum climb duration) are tuned on the PO's CIM 2026 task 10
  flights and then fixed in tests.

## Test mapping (filled in after build)
| AC | Test(s) | Status |
|---|---|---|
