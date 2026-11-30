# Spec 005 · Routes from the flights: where to fly, what to avoid, how high

- **Backlog items**: B-040 (new; brings together B-008 hotspots, B-009 danger layer, B-013 fast
  pilots and the route part of B-006)
- **Status**: Draft (2026-11-30), waiting for the PO's confirmation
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
   Each square shows the climbs that started there: number of climbs and flights, median climb
   rate (m/s), median top (GPS height above sea level) and the usual time of day. Fewer than
   3 flights: shown as "weak".
3. **AC3 – Danger map**
   - **Outlanding**: a flight that ends more than 1 km from any airfield or gliding site (the
     organisers' file) and not at the finish; its landing position, day and the height and place
     where its last climb ended.
   - **Low save**: a flight that got below 300 m above the terrain away from an airfield and then
     climbed away; where, how low, and how long it took to climb out.
   Clusters (within 3 km) are counted and shown; one event on its own is shown smaller.
4. **AC4 – Routes**
   The glides of 15 m flights (from the end of one climb to the start of the next) are grouped
   by where they start and end (thermal areas from AC2, within 3 km) and their direction. A group
   with at least 5 flights is a **route**. Each route shows: start area, end area, how many
   flights and days, how many of them fast, the typical path (median track), typical start and
   arrival heights (GPS), and the share of pilots who reached the end without landing out.
5. **AC5 – Heights per route (safety engine of spec 004)**
   For each route:
   - **commit height** at its start: the height needed to glide along the typical path to the
     best usable field within 3 km of the route's end (spec 004 assumptions: LS3 polar 20 %
     worse, headwind, 300 m arrival, 150 m above terrain all the way, 30 m GPS margin, no lift);
     no usable field there → "no field at the end";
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
   numbers, fields) for Google Earth, and `data/routes/routes.csv`. Everything stays under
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
