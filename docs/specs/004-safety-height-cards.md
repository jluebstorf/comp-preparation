# Spec 004 · Safety-height cards for key crossings

- **Backlog item**: B-006
- **Status**: Draft (2026-11-30) → Confirmed by PO (2026-11-30; terrain clearance still open)
- **Size**: L

## Summary (plain language)
A new command, `comp-prep cards`, makes one card for each key crossing around Rieti
(Terminillo, Gran Sasso, Sibillini / Norcia, Velino–Sirente, Val Roveto, the passes toward
Foligno). Each card answers three questions for the pilot:
- **Minimum safe height**: below this you cannot reach a usable field with margin: climb first.
  Computed from the terrain, a pessimistic LS3 polar, a headwind, a 300 m arrival height and a
  30 m GPS margin. Never taken from other pilots' flights.
- **Typical fast height**: how high the fast 15 m pilots actually crossed (from past
  competitions, with the number of flights behind it).
- **Top of the useful band**: above this, the fast pilots stopped climbing and went.
Each card lists its assumptions, the fields it relies on (with "checked by you" or "rated by
streckenflug.at, not checked by you"), and warnings (e.g. "15 m pilots crossed lower than the
safe height"). All heights are **GPS height above sea level, as on your LX9070** (ADR-0011).
The result is one printable page with all cards plus a CSV file.

## User stories
- As the pilot, I want a minimum safe height for each key crossing, so that I know when I must
  climb before I go.
- As the pilot, I want to see how high the fast pilots crossed and where they stopped climbing,
  so that I don't climb higher than needed.
- As the pilot, I want every number to say what it assumes and how many flights stand behind it,
  so that I can judge how much to trust it.

## Acceptance criteria
1. **AC1 – Crossings defined in one file**
   Given the file `sections/sections.csv` in the repository (name, start point, end point,
   corridor width, notes; editable in Numbers)
   When `comp-prep cards` runs
   Then one card is made per crossing. The first version holds the six crossings above, drawn by
   the agent from past tasks; the PO corrects them. A crossing with an unreadable or impossible
   point (> 500 km from Rieti) stops the run with the line number.
2. **AC2 – Minimum safe height (oracle-tested)**
   For points every 500 m along the crossing line, the height needed to glide to the best usable
   field is computed:
   - fields only from `landables_for_safety` (spec 003), field height = terrain at the field;
   - glide with the **standard LS3 polar, sink rate 20 % worse** than the book, flown at the
     speed for best glide in the headwind;
   - **headwind** = a wind of the 75th percentile of the past days' wind speeds at that height
     (spec 002 day wind), at least 15 km/h, always blowing against the glide (see open question 4);
   - arrival **300 m above the field** + **30 m GPS margin**; the glide path must also stay at
     least **150 m above the terrain** all the way (Copernicus, checked every 25 m along the path,
     finer than the 30 m grid, taking the highest grid point around each check so no peak is missed);
   - no warm-air credit, no lift assumed.
   The card's minimum safe height is the highest of these values along the crossing (rounded up
   to the next 10 m), and the card names the point where it occurs and the field it relies on. A
   point from which no field can be reached even from 4000 m is reported as "no safe glide:
   do not cross here", never as a number. Hand-checked oracle tests cover a flat case, a ridge in
   the glide path and a headwind case.
3. **AC3 – Observed heights from past flights**
   From the 15 m flights (CIM/CCR 2025-2026, `comp-prep flights` data) the tool finds every flight
   that flew through the crossing's corridor in the crossing direction and records its GPS height
   (m MSL, ADR-0011) at entry and the top of its last climb before entry, and its crossing speed.
   - **Typical fast height** = median entry height of the fastest third (by crossing speed);
   - **Top of the useful band** = median top of the last climb before entry, fastest third;
   - each value states the number of flights and days; with fewer than 5 flights it says "weak"
     and is shown greyed; with none it says "no data".
   Flights marked "not reliable" or "altitude uncertain" (spec 002), and logs whose GPS datum is
   unknown, are left out and counted.
4. **AC4 – Warnings**
   A card warns when: 15 m pilots entered below the minimum safe height (how many, lowest height),
   the relied-on field is rated but not checked by you, rated Kat B (with its caution text), has
   an old rating, or is Kat C (emergency only: then the card also shows the minimum safe height
   without Kat C fields); the band comes within 300 m of an airspace limit given in pressure terms
   (ADR-0011, condition 3).
5. **AC5 – Output**
   `data/cards/cards.html` (printable, one card per half page, A4 and A5 kneeboard) and
   `data/cards/cards.csv`, listing per card: name, minimum safe height, typical fast, top of band,
   relied-on field(s), assumptions, sample sizes, warnings. Files stay under `data/` (not in git).
   Re-running with the same inputs gives the same result.
6. **AC6 – Assumptions are visible and in one place**
   The assumptions (polar and degradation, headwind, arrival height, GPS margin, terrain
   clearance) live in one settings file in the repository and are printed on every card. A
   changed setting changes every card.

## Out of scope
- The map (B-015); the cockpit export (B-007); forecast-based "today" cards (B-030).
- Ridge lift or "follow the ridge" final glides (B-027).
- The PO's own flights (B-014).

## Open questions (for the PO)
1. ~~LS3 polar source~~ — PO, 2026-11-30: use a public polar database. Taken from the XCSoar
   polar list ("LS-3": reference mass 383 kg; 93 km/h −0.64 m/s, 127 km/h −0.93 m/s,
   148.2 km/h −1.28 m/s; best glide ≈ 41 at ≈ 104 km/h; with sink 20 % worse ≈ 34.5; source
   recorded in the settings file). The PO can compare it with the LS3 polar in the LX9070.
2. **Terrain clearance en route: 150 m** above the terrain along the glide path (separate from
   the 300 m arrival height). OK?
3. ~~Fastest third~~ — PO, 2026-11-30: yes.
4. ~~Headwind for a general card~~ — accepted with the spec (PO "yes", 2026-11-30): default below. You agreed "the day's headwind, at least 15 km/h", but these
   cards are not for one day (day cards come with B-030). Default: a wind that past days
   reached or exceeded one day in four (75th percentile), at least 15 km/h, always as a
   headwind. Alternative: a fixed 15 km/h, or 25 km/h.

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Reliability | **yes – worst outcome** | Minimum safe heights only from computation with pessimistic assumptions and `landables_for_safety`; oracle tests; "no safe glide" instead of a number; observed heights never lower a safety height |
| Privacy & data | low | Uses flight logs locally; cards show no pilot names; output under `data/` |
| UX & scope | yes | New command and printable page; layout confirmed with the PO after a first version |
| Cost, security, compliance | none | Local, €0 |

## Data note
The flight logs are only on the PO's Mac (not in git). The agent can build and test with synthetic
data and compute the minimum safe heights here (terrain and fields are available); the observed
heights (AC3) are first computed when the PO runs the command on the Mac.

## Decisions
- PO, 2026-11-30: GPS height with three conditions (ADR-0011); defaults for crossings, arrival
  300 m, polar −20 %, headwind ≥ 15 km/h, GPS margin 30 m, no warm-air credit, 15 m data for the
  observed heights, one printable page + CSV.
