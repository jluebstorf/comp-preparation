# Handover (2026-11-30, end of the spec 005 session on the PO's Mac)

Work runs in Claude Code on the PO's Mac, in this folder: the flight logs live only here
(ADR-0007). Read this first, then `backlog/BACKLOG.md`.

## Where we are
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
