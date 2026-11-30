# Spec 005 · Routes from the flights: where to fly, what to avoid, how high

- **Backlog items**: B-040 (new; brings together B-008 hotspots, B-009 danger layer, B-013 fast
  pilots and the route part of B-006)
- **Status**: Confirmed by the PO (2026-11-30)
- **Size**: XL (built in steps, each one useful on its own)

## Summary (plain language)
The PO does not know where to fly around Rieti; that is the point of the tool (PO, 2026-11-30).
From the 15 m flights of past competitions it finds:
1. **where pilots fly** (traffic), **where they climb** (thermals) and **where it goes wrong**
   (outlandings and low saves);
2. the **routes**: the glides between good climb areas that many pilots, and especially the fast
   ones, used;
3. for each route **how high you must be at its start** to reach a usable field at the other end
   (commit height, with the safety engine of spec 004), where the **point of no return** is, and
   whether the route leads into an area where pilots **often land out** ("trap");
4. the **fields** along the routes, so the PO can learn them.
The results are layers for Google Earth (and a printable map later, B-038). The safety rules are
unchanged: commit heights are calculated, never taken from other pilots; observed heights are
shown next to them, labelled with the number of flights.

## User stories
- As the pilot, I want to see where the 15 m pilots flew and climbed, so that I learn the routes.
- As the pilot, I want to see where pilots landed out or got very low, so that I avoid those areas.
- As the pilot, I want for each route the height I need at its start, the point of no return and a
  warning when it leads into an outlanding area, so that I never cross into a trap.
- As the pilot, I want the usable fields along each route, so that I can learn them.

## Acceptance criteria
1. **AC1 – Traffic map**
   On a grid of 1 km squares over the competition area, each square shows how many different
   15 m flights passed through it while gliding, and how many of those were fast flights (the
   fastest third of the day's finishers by speed). Squares with fewer than 3 flights are not shown.
2. **AC2 – Thermal map**
   Only climbs gaining ≥ 200 m count; climbs before the pilot's start time are a separate
   "before the start" layer. Each square shows the climbs that started there: number of climbs and flights, median climb
   rate (m/s), median top (GPS height above sea level) and the usual time of day. Fewer than
   3 flights: shown as "weak".
3. **AC3 – Danger map** (rules changed by the PO, 2026-11-30)
   - **Outlanding**: a flight that did not finish and ends more than 2.5 km from any airfield or
     gliding site (the organisers' file); its landing position, day and the height and place
     where its last climb (gain ≥ 200 m) ended.
   - **Landed at an airfield**: a flight that did not finish and ends within 2.5 km of an
     airfield other than Rieti; shown separately from field landings.
   - **Engine save**: an engine signal lasting ≥ 60 s with ≥ 50 m height gain counts as an
     outlanding at the place where the engine started.
   - **Low save**: a climb of ≥ 200 m whose lowest point just before it is below 300 m above the
     valley floor (lowest ground within 2 km), more than 3 km from an airfield; where, how low,
     and how long it took to climb out.
   Clusters (within 3 km) are counted and shown; one event on its own is shown smaller.
4. **AC4 – Routes**
   The glides of 15 m flights (from the end of one climb to the start of the next) are grouped
   by where they start and end (climb areas of 8 km radius built from the thermal squares of AC2;
   PO, 2026-11-30) and their direction. A group with at least 5 flights on at least 3 different
   days is a **route** (one day's gaggle is not a pattern; PO, 2026-11-30). Each route shows: start area, end area, how many
   flights and days, how many of them fast, the typical path (median track), typical start and
   arrival heights (GPS), and the share of pilots who reached the end without landing out.
5. **AC5 – Heights per route (safety engine of spec 004)**
   For each route:
   - **commit height** at its start: the height needed to glide along the typical path and on
     from its end to the best usable field, at any distance (PO, 2026-11-30: with 37 usable fields
     none lies within 3 km of a route's end; the card names the field and its distance) (spec 004 assumptions: LS3 polar 20 %
     worse, headwind, 300 m arrival, 150 m above terrain all the way, 30 m GPS margin, no lift);
     no usable field reachable from below the highest start height → "no field at the end";
   - **point of no return**: the last point on the path from which the start area's best usable
     field can still be reached;
   - **trap warning** when, of the pilots who flew the route, a large share (default ≥ 20 %, with
     at least 3 cases) landed out within 20 km after its end, or when there is no usable field at
     the end;
   - the fast pilots' start and arrival heights next to the commit height, never instead of it.
6. **AC6 – Fields along the routes**
   Each route lists the usable fields within 3 km of its path (name, kind, height, "checked by
   you" or "rated by streckenflug.at", colour, and the caution text), so the PO can learn them.
7. **AC7 – Output**
   `data/routes/routes.kml` with switchable layers (traffic, thermals, danger, routes with their
   numbers, fields) for Google Earth, and `data/routes/routes.csv`; the maps also as
   `traffic.csv`, `thermals.csv` and `danger.csv`. Everything stays under
   `data/` (other pilots' flights, ADR-0007). No pilot names anywhere.
8. **AC8 – Runs on the PO's Mac**
   The command `comp-prep routes` reads the flight database of `comp-prep flights`, the logs and
   the geo database; it prints how many flights, climbs, glides, outlandings and routes were found.
   The thresholds (grid size, minimum flights, cluster distance, trap share) are in one settings
   file in the repository.

## Out of scope (for now)
- The printable kneeboard map (B-038), wind and lee dependence (B-037), ridge-lift credit (B-027).
- Classes other than 15 m (decide after the first run, PO 2026-11-30).
- Day-specific planning with a forecast (B-030).

## Guardrail impact
| Concern | Impact | How it's handled |
|---|---|---|
| Reliability | **yes – worst outcome** | Commit heights only from the safety engine and usable fields; observed heights shown beside them with sample sizes; trap warnings; "no field at the end" instead of a number |
| Privacy & data | yes | Other pilots' flights: processed only on the PO's Mac (Remote Control), output only under `data/`, no pilot names, flight IDs never printed |
| Performance | low | ~700 logs once; grid and clustering in seconds to minutes |
| UX & scope | yes | Google Earth layers first (the PO already uses it); printable map later (B-038) |
| Cost, security, compliance | none | Local, €0 |

## Open questions (for the PO)
1. **Google Earth first** for looking at the maps and routes (the PO already uses it; no new
   software), the printable map after (B-038)? Default: yes.
2. **"Fast"** = fastest third of the day's finishers (as for spec 004)? Default: yes.
3. Thresholds as above (1 km squares, routes from 5 flights, low save below 300 m above terrain,
   trap ≥ 20 % outlandings)? They can be changed in the settings file later.

## Decisions
- PO, 2026-11-30: the routes come from the flights, not from the PO; what to avoid comes from
  outlandings and low saves; commit height + point of no return + trap warning per route; usable
  fields within 3 km of the end; ridge credit later; order: maps → routes with heights →
  kneeboard map; data access by connecting the PO's Mac (Remote Control).
- PO, 2026-11-30: spec confirmed - Google Earth first (printable map after, B-038); "fast" =
  fastest third of the day's finishers; starting thresholds as in AC1-AC5 (changeable in the
  settings file).

## Findings from the real flights (2026-11-30, before building)
Explored on the PO's Mac with `comp-prep flights`, `comp-prep cards` and throw-away queries.
- **Data**: 667 logs, **547 of them 15 m** (4 competitions, 27 days, 45 class-days with
  finishers); 496 with a checked altitude, 51 "altitude uncertain". 41 flights are scored in two
  classes (e.g. "unificata" next to "corsa") and must be counted once.
- **Results**: 512 finished, 91 did not. Of the flights that did not finish, 57 landed back at
  Rieti, 8 at another airfield (Terni, Preturo, Foligno, Castiglione, Celano) and **11 in a field
  or away** - about 3.5 % of all flights land away from home.
- **Engine**: 54 15 m flights have engine-sensor signals, but most are short noise; 27 signals in
  20 flights last ≥ 60 s and gain ≥ 50 m (likely a real engine save).
- **Home landings**: gliders stop 0.6-1.2 km from the RIETI waypoint, so the "1 km from an
  airfield" rule of AC3 would call many home landings outlandings.
- **Low saves**: 395 of 547 flights get below 300 m above the terrain directly below them
  (2,294 times) - this is ridge flying close to the slope, not danger. Measured above the
  valley floor (lowest ground within 2 km): 46 times in 29 flights - plausible.
- **Climbs**: 45 % of the detected climbs gain less than 100 m (short turns, ridge bumps);
  climbs gaining ≥ 200 m: 7,208 (13 per flight, median 2.1 m/s). The busiest squares are
  around Rieti before the start (one 5 km square: 344 flights).
- **Glides**: median 7 km, 10 % longer than 35 km (up to 277 km of straight flight along the
  ridges); 4,390 "glides" end higher than they started (ridge and dolphin flying). Between climbs
  of ≥ 200 m the hop is median 17 km (10 % longer than 45 km).
- **Routes look feasible**: hops between climb areas (5 km squares) used by ≥ 5 flights: 192;
  by ≥ 10: 27; by ≥ 20: 11.
- **Crossing lines of spec 004**: 0-4 flights crossed each guessed line in the expected
  direction although 68-443 came into each corridor - confirms the routes must come from the
  flights.

## Rule changes (proposed 2026-11-30, accepted by the PO the same day)
1. **Low save** = below 300 m above the valley floor (lowest ground within 2 km), more than 3 km
   from an airfield, followed by a climb of ≥ 200 m (instead of 300 m above the terrain below).
2. **Landed at home / at an airfield** = flight ends within 2.5 km of an airfield (instead of
   1 km); a landing at another airfield during a task is shown on the danger map as "landed at
   airfield", separately from field landings.
3. **Engine save** (engine signal ≥ 60 s with ≥ 50 m height gain) counts as an outlanding at the
   place where the engine started.
4. **Climbs** used for the thermal map and the routes: gain ≥ 200 m; climbs before the pilot's
   start time are shown as a separate "before the start" layer.
5. Flights scored in two classes are counted once.
- PO, 2026-11-30: all five rule changes above accepted ("Yes, all 5"); AC2 and AC3 updated.
  Flights scored in two classes count once; a flight is "fast" if it is in the fastest third of
  the finishers of a class on that day.

## How step 1 (maps) reads the rules (built 2026-11-30)
- **Traffic** counts gliding after the pilot's start (after release if the start is unknown), so
  the busy start area before the start does not swamp the map (same split as the thermals).
- **Engine saves** count from the pilot's start; engine signals of one flight within 15 min of
  each other are one save (engine on/off). Engine use before the start (relight near Rieti) is
  not a route danger.
- **Home airfield** = an airfield at least 10 % of the flights took off from (Rieti); landings
  there are never "landed at another airfield", also for logs that start after takeoff.
- **Low point** = the lowest GPS height from 2 min before a climb of ≥ 200 m starts to its first
  minute. A GPS height more than 50 m *below* the valley floor is a faulty log (counted, not
  judged); found once on the real data (a log without a GPS height on the ground).
- Airfield positions for "where did the flight end" come from `airfields_for_flight_ends` in
  `geo/safety.py`: positions only, never used for safety heights.
- **Engine saves cluster with field outlandings** (both are outlandings) and share one layer;
  their own icon stays.
- **Heights only from trusted logs** (ADR-0011 condition 1, as for the cards): a log that is not
  reliable, has an uncertain altitude or an unknown GPS datum gives no low points and no climb
  tops; its positions still count. A low point without a GPS height is counted, never dropped.
- If more than 20 % of the flights cannot be used, the command stops and keeps the old maps.
  What was analysed and left out is written into the KML description and `summary.txt` ("an
  empty area means no recorded event, not a safe area").
- First real run (547 flights): 11 field outlandings, 22 engine saves, 8 landings at other
  airfields, 1 low save; 53 flights without trusted heights (their low points not judged);
  5,146 climbs after the start, 2,062 before.
- PO, 2026-11-30 (after looking at the first maps in Google Earth: "too busy"): on the map,
  traffic only from 30 flights per square (see-through, yellow -> red); thermals as dots, light
  blue (weak) -> purple (strong), off by default, from 5 flights, fewer in their own layer. The
  CSV tables still list every square from 3 flights. Both thresholds are in the settings file.
- PO, 2026-11-30 (the map "looks like one route"): a faint layer for squares with 10-29 flights,
  off by default, so less-used routes can be switched on; the routes themselves come in step 2.
- PO, 2026-11-30 (after the first routes on the real data: no usable field within 3 km of any of
  95 route ends; 75 of them from a single day): the commit height goes to the best usable field
  at any distance from the route's end; climb areas of 8 km radius; a route needs pilots on at
  least 3 different days. First real run: 104 routes, 102 with a commit height (1,390-3,980 m,
  median 2,220 m), 2 trap warnings (no field reachable from the end below 4,000 m).

## How step 2 (routes) reads the rules (built 2026-11-30)
- **Climb areas**: thermal squares busiest first; a square becomes an area centre unless it is
  within 8 km of an earlier one; every climb belongs to the nearest centre within 8 km; areas
  with climbs from fewer than 5 flights are dropped. Named T1, T2, ... by flights.
- **Hops**: from the end of a climb of 200 m or more to the start of the next, after the pilot's
  start; a flight without a start time gives no hops (counted in the summary).
- **Reached share**: a pilot whose last climb before an outlanding, engine save or landing at
  another airfield was in the start area, and who came down within 8 km of a route's path from
  it, did not reach the end of that route (the nearest one); landings at airfields are shown
  separately. A glide with an engine run inside it does not count as reaching the end (the
  engine save counts as not reached); a pilot counts as failed only before reaching the end.
- **Trap count**: of the route's pilots, those who landed out (field or engine) after arriving and
  within 20 km of the end area's centre.
- **Observed heights**: medians from fewer than 3 flights are shown as "too few".
- **Point of no return**: from the unrounded commit height, no lift, back to the start area's
  best usable field; unknown terrain on the way back counts as out of reach.
- PO, 2026-11-30 (screenshot of the routes in Google Earth: unreadable, plain pins): routes with
  10+ pilots shown at first, the rest and the points of no return in layers that start off;
  labels a quarter of the way along each route; a test now checks that every map symbol is
  defined (the route, field and point-of-no-return symbols were missing from the file).

## Labels per climb area (B-044, PO 2026-11-30)
- Measured on the real 104 routes: no two routes run within 2 km of each other along their whole
  length in the same direction (closest twins: R26/R29 from T5, at most 3.2 km apart). The
  clutter in the L'Aquila-Fucino corridor comes from short and long routes sharing one corridor,
  each with its own start and so its own commit height. Merging them would show a height that
  belongs to another start.
- PO decision (option B): no routes are merged and no height changes. Each climb area has **one
  label** at its centre listing every route that starts there with that route's own commit
  height, busiest first (`T5 → T2 2720 m · T4 3010 m · T9 3000 m`; `no field` / `TRAP` as
  before). An area where routes only end is labelled with its name. Lines are thinner (2 px);
  the arrow at each line's end still shows the direction. Busy and quieter routes keep their own
  layers, each with its own area labels. Clicking a line or a label shows the full route text.
- Merging true twins stays possible later if the map is still too busy.
- Tidy-up after the PO's screenshot (2026-11-30): arrows are smaller and point from the line's
  start to its end (the median path wobbles inside the end area, so its last leg could point
  backwards); lines that end within 1.5 km of each other, flown within 45° the same way, share
  one arrow (a trap arrow never shares a plain one). An area label moves up to 4 km off its
  centre when a danger symbol lies within 2.5 km of it. Only the point is kept clear: Google
  Earth writes the text left, right or centred, depending on the screen, so text can still
  cross a symbol.
