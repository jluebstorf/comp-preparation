# 0013 · Computed heights on parts of a task without route data

- **Status**: Accepted
- **Date**: 2026-12-01
- **Decided by**: Product Owner (D1 in spec 006, 2026-12-01: "computed")

## Context
The task kneeboard (spec 006) joins known routes from past flights into ways around the day's
task. A task often runs through parts where no route is known, for example a turnpoint nobody
turned in past competitions. Something has to be shown there. Showing nothing leaves a hole in
the pilot's plan. Showing a number that looks like the observed routes' numbers would suggest a
certainty that does not exist (the brief's worst outcome: suggesting that a height or route is
safe when it is not).

## Options considered
### Option A — no height: "no route data, your judgement"
- Benefits: nothing computed is mistaken for experience.
- Risks: the pilot has no number at exactly the parts he knows least.
- Cost: none. Effort: small. Reversibility: easy.

### Option B — a computed height, marked "computed, no flights"
The spec 004 safety engine (the same one behind every commit height: degraded polar, headwind,
300 m arrival, 150 m above terrain, GPS margin, no lift, only usable fields) is run along the
straight line of the gap.
- Benefits: a conservative number where the pilot needs it most; the same rules as everywhere.
- Risks: a straight line is not how pilots fly (they deviate for lift and terrain); the number
  could be read as "flown and proven".
- Cost: none. Effort: small (the engine exists). Reversibility: easy.

## Decision
Option B (PO, 2026-12-01). The risks are handled in the sheet:
- the gap is drawn as a dashed line, its height is labelled "computed, no flights";
- an option with a gap is never better than CAUTION;
- the height comes only from the safety engine and `landables_for_safety` (ADR-0008, ADR-0010),
  rounded up; an unknown terrain on the way gives no number ("terrain unknown");
- the commit height is needed at the start of the gap, so that the pilot sees it before leaving
  the last known climb area.

## Consequences
- The planner can always produce a complete way around a task, even far from known routes.
- The safety label still tells the pilot how much experience lies behind each part.
- Recorded alongside: the sheet is drawn with matplotlib (agent's choice, guardrail-neutral:
  widely used, free, PSF-style licence compatible with this private tool, no network use).
