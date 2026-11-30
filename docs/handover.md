# Handover (2026-11-30): continue on the PO's Mac

The cloud session that built specs 003-005 could not reach the flight logs (they live only on the
PO's Mac, ADR-0007). Work continues in a Claude Code session running on the Mac, in this folder.

## Where we are
- **Done and reviewed** (branch `claude/beautiful-euler-lm705i`, PR #5): streckenflug.at ratings
  (spec 003 AC9-AC11, ADR-0010); safety-height engine and `comp-prep cards` (spec 004, ADR-0011);
  crossing lines to/from Google Earth and a per-crossing diagnosis.
- **Learned from the PO**: the six crossing lines of spec 004 were the agent's guesses and are not
  useful. The PO does not know where to fly; **the routes must come from the 15 m pilots' logs**
  (see spec 005). The spec 004 engine (polar, terrain, margins, usable fields) stays and becomes
  the height calculator for the discovered routes.
- **Next**: spec 005 `docs/specs/005-routes-from-flights.md` (B-040), status Draft. The PO answered
  the approach questions (2026-11-30, recorded in its "Decisions"); **still to confirm**: its three
  open questions (Google Earth first; "fast" = fastest third; starting thresholds). Then build in
  steps: traffic/thermal/danger maps → routes with commit height, point of no return, trap
  warning, fields → kneeboard map (B-038).

## First steps in the new session
1. Ask the PO to confirm spec 005 (its three open questions).
2. Run `uv run comp-prep flights` and `uv run comp-prep cards`; read the per-crossing diagnosis
   (15 m logs read / came into the corridor / crossed the other way). It shows whether the flight
   data is complete and whether the 15 m flights are recognised (the first run found 0 crossings).
3. Explore the real flights before designing the route clustering (how many 15 m flights, climbs,
   glides, outlandings).

## Open items the PO knows about
- B-034: the PO's own field pass before the competition; B-035/B-036: review minors;
  B-037: direction/wind dependence; B-038: kneeboard map; B-039: Condor training task
  (an Apennines scenery exists).

## Update 2026-11-30 (session on the PO's Mac)
- Spec 005 confirmed (Google Earth first, fast = fastest third, starting thresholds) and five
  rule changes accepted after exploring the real flights (see the spec's "Findings" and "Rule
  changes").
- **Step 1 built and reviewed** on branch `feat/005-routes-from-flights`: `comp-prep routes`
  writes traffic, thermal and danger maps (`data/routes/`). ADR-0012 and a guardrail rule allow
  unchecked airfield positions only for past flight ends. Review minors: backlog B-042.
- **Next**: step 2 (AC4-AC6): routes between thermal areas, commit height with the spec 004
  engine (`cards.settings` from `sections/assumptions.toml`, fields only from
  `landables_for_safety`), point of no return, trap warning, fields along each route. Put the
  commit-height code in its own module (not on ADR-0012's allowed list); split `run_routes`
  first (B-042). Reuse the single pass over the logs.
- **Step 2 built** (same branch, 2026-11-30): routes between 8 km climb areas (5+ flights, 3+
  days), commit height to the best usable field at any distance (PO decisions), point of no
  return, trap warning, fields. First run: 104 routes, 102 with a commit height. Next: the
  kneeboard map (B-038) and the PO's field pass (B-034, more usable fields = lower commit heights).
