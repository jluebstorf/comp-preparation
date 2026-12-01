# Handover (2026-12-01, end of the spec 006 step 1 session on the PO's Mac)

Work runs in Claude Code on the PO's Mac, in this folder: the flight logs live only here
(ADR-0007). Read this first, then `backlog/BACKLOG.md`.

## Where we are (2026-12-01, later): spec 006 step 2a (AAT) built and reviewed
- Branch `feat/006-step2-aat` (on top of `feat/006-task-kneeboard`, neither merged):
  `uv run comp-prep task <task.cup|.tsk> [--speed <km/h>]` plans assigned area tasks: turn
  choices at climb areas, the fast pilots' past turn spots and depth points, fitted to the
  minimum time + 5 min; per area nearer / planned / farther with minutes, commit height and
  label, "be here by". Run `comp-prep routes` first (network.json format 3: turn spots, typical
  AAT speed 121 km/h). Rules: spec 006 "How step 2a reads the rules"; check: AC13.
- Found in review: SeeYou A12 points back to the turnpoint (sector opens to A12+180), checked
  on 19 real logs. Review minors: B-048. Next: B-047 (ridge stretches, step 2b, needs
  clarifying), B-034 (more checked fields lowers many UNSAFE labels).
- Past AAT tasks as .cup files for testing: rebuilt from the catalogue by a one-off script
  (not committed), in `data/tasks/past/*-aat.cup`.

## Where we were (2026-12-01, earlier)
- **Spec 006 step 1 (B-038, racing tasks) is built and reviewed** on branch
  `feat/006-task-kneeboard` (not merged yet): `uv run comp-prep task <task.cup|.tsk>
  [--finish-min <m MSL>]` writes `data/tasks/out/<date>-<task>.pdf` (A5: per option a map page
  and 1-2 pages of critical points). Needs `comp-prep routes` first (writes
  `data/routes/network.json`). Rules as built: spec 006 "How step 1 reads the rules"; check
  against 5 past tasks: spec 006 AC9.
- PO decisions 2026-12-01: computed heights in gaps (ADR-0013); rule B (above median climb top
  = CAUTION, above 90th percentile = UNSAFE).
- PO 2026-12-01: the straight start leg and straight final glide may be OK (CAUTION only for
  their own reasons, not for "no route data").
- Next: step 2 (AAT, AC10-AC11): the architecture review's three prerequisites are in the
  review notes: full zone shape, shared leg caches across planner runs, fast pilots' speed in
  network.json (format 3). Review minors: B-046.
- Past racing tasks as .cup files for testing can be rebuilt from the catalogue (`task_points`
  table) with a short script (not committed: it is a one-off).

## Earlier (2026-11-30)
- **Spec 005 (B-040) is done and merged**: `uv run comp-prep routes` writes
  `data/routes/routes.kml` (Google Earth) and CSV tables:
  - maps: traffic, thermals, danger (outlandings incl. engine saves, landings at other airfields,
    low saves above the valley floor);
  - 104 routes between 8 km climb areas (5+ pilots on 3+ days), each with a commit height (spec 004
    engine, fields checked by the PO only), point of no return, trap warning, observed heights and
    fields along it. Routes with 10+ pilots are shown first.
  - Rules and PO decisions: `docs/specs/005-routes-from-flights.md` (sections "Rule changes",
    "Decisions", "How step 1/2 reads the rules"); ADR-0012 (airfield positions only for past
    flight ends, guardrail rule).
- Order of commands on fresh data: `comp-prep catalogue` -> `flights` -> `geo` -> `routes`
  (about 1 minute). `comp-prep cards` (spec 004) still works but its six crossing lines were
  guesses; the routes replace them.
- `gh` (GitHub CLI) is not installed on the Mac: the PO opens pull requests from the link GitHub
  shows after a push.

## What the PO learned from the maps
- Two main corridors: Terni-Spoleto-Foligno (north-west) and Rieti-Antrodoco-L'Aquila side-Fucino
  (south-east), flown both ways; commit heights there about 1,500-3,000 m.
- Commit heights are often above the fast pilots' start heights (no lift, polar 20 % worse,
  headwind): that is the intended safety margin.
- Only 37 usable fields: none within 3 km of a route's end. More checked fields (B-034) lower the
  commit heights directly.

## Next (the PO owns the order)
- **B-034**: the PO's own field pass (more usable fields).
- **B-038**: printable kneeboard map with the numbers on it (needs clarifying first).
- **B-044 done** (branch `feat/044-merge-parallel-routes`): one label per climb area with each
  route's own commit height; no routes merged (none run side by side, spec 005 "Labels per
  climb area"). Follow-up B-045 (overlapping labels when the quieter layer is on).
- Review minors: B-041, B-042, B-043. Other open items: B-035/B-036, B-037 (wind), B-039 (Condor).
