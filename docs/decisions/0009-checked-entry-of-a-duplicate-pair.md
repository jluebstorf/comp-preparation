# 0009 · The checked entry of a duplicate pair may be used

- **Status**: Accepted (supersedes the duplicate bullet in ADR-0008's consequences)
- **Date**: 2026-11-30
- **Decided by**: Product Owner (on agent recommendation)

## Context
ADR-0008 and spec 003 blocked both entries of a duplicate pair from every safety calculation. In
the organisers' file this blocks Rieti itself (RIETI and the finish point 000RietiFin), Lavello and
Vallesanta, which are the same field listed twice.

## Options considered
### Option A — keep blocking both entries
- Benefits: simplest; never wrong in the unsafe direction.
- Risks: the home airfield and other real fields can never be used; the PO would have to work
  around it. Cost €0, reversible.

### Option B — the PO checks exactly one entry; it is used if both entries agree (chosen)
- Benefits: real fields become usable; the PO decides which entry is right.
- Risks: a wrong pick by the PO; mitigated because the entries must describe the same place.
- Cost €0, small effort, reversible.

## Decision
Option B (PO, 2026-11-30). An entry with a duplicate finding is used only if the PO marked it
`checked = yes`, none of its twins is checked, name and code differ from every twin (compared
ignoring upper/lower case), and every twin is within 200 m with both elevations stated and within
20 m. The twins stay blocked. In every other case all entries stay blocked. The released entry
carries the non-blocking finding "duplicate (resolved)", shown with the field.

## Consequences
- `comp_prep.geo.checks.resolve_duplicates` applies the rule after the checked list is merged.
- The guardrail and `landables_for_safety` are unchanged: "duplicate" stays a blocking finding.
