# 0012 · Airfield positions (unchecked) only to tell where a past flight ended

- **Status**: Accepted
- **Date**: 2026-11-30
- **Decided by**: Agent (guardrail-neutral: it tightens ADR-0008, adds no safety use), within the
  spec 005 rules the PO accepted on 2026-11-30

## Context
The danger map (spec 005, AC3) must tell whether a past flight ended at an airfield (home, or
"landed at another airfield") or in a field (an outlanding). The PO's rule names "any airfield or
gliding site (the organisers' file)". `landables_for_safety` (ADR-0008) returns only fields the
PO checked or that streckenflug.at rated with a confirmed position; any airfield missing from it
would turn every landing there into an outlanding, and until the PO's own field pass (B-034) that
can include Rieti itself. ADR-0008 lets only that one
function read the waypoint table, so that an unchecked field can never reach a safety height
(the brief's worst outcome: listing a field that is not landable).

## Options considered
### Option A — a second, narrow reader in `geo/safety.py`
`airfields_for_flight_ends` returns name and position only (`AirfieldPosition`: no height, no
runway, no check status) of the organisers' airfields and gliding sites, impossible positions left
out. A new guardrail rule allows it to be used only by the danger-map code
(`routes/flight.py`, `routes/maps.py`, `routes/run.py`).
- Benefits: the PO's rule works; nothing a safety calculation could use is returned; the use is
  enforced by a test, not only by a comment.
- Risks: a future change could widen the allowed files; the guardrail test makes that visible.
- Cost: none. Effort: small. Reversibility: easy.

### Option B — use `landables_for_safety`
- Risks: home landings and landings at unchecked airfields counted as outlandings: a wrong danger
  map.

### Option C — read the organisers' file again in `routes`
- Risks: breaks ADR-0008 and its guardrail; two code paths to keep in step.

## Decision
Option A. Safety heights, reach and "fields along a route" (spec 005 AC5-AC6) still use only
`landables_for_safety`.

## Consequences
- `tests/guardrails/test_landables_only_via_safety_function.py` gains a rule: the names
  `airfields_for_flight_ends`, `AirfieldPosition` and `nearest_airfield` may appear only in `geo/safety.py` and the
  three danger-map files. The commit-height code of spec 005 step 2 goes into its own module,
  which is not on that list.
- ADR-0008 stays in force unchanged.
