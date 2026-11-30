# 0010 · streckenflug.at rating stands in for the PO's check (for now)

- **Status**: Accepted (amends ADR-0008's rule "a field is used for safety only after the PO has
  checked it")
- **Date**: 2026-11-30
- **Decided by**: Product Owner (on agent recommendation)

## Context
ADR-0008 and spec 003 allow a landable field in a safety calculation only after the PO marked it
`checked = yes`. The PO cannot check 67+ fields now; the manual pass belongs immediately before the
competition. Meanwhile B-006 (safety-height cards) needs landable fields to work with.
The Austrian club streckenflug.at publishes a catalogue of outlanding fields for the region
("Landewiesen", .cupx) with categories in the name: "Kat A" (preferred), "Kat B" (caution), and
"Kat C" (emergency only), each with the year of the rating. The PO downloaded it for private use
(its terms allow private use only; no copying or passing on).

## Options considered
### Option A — keep "PO-checked only"
- Benefits: strictest; nothing changes.
- Risks: no field is usable until the PO's manual pass, so B-006 cannot be tried on real data.
- Cost €0, reversible.

### Option B — the catalogue rating stands in for the PO's check, under conditions (chosen)
- Benefits: B-006 can work with real fields now; a second, independent source (a club that
  inspects fields) instead of the organisers' list alone.
- Risks: no field has been inspected by the PO; ratings can be old (2000, 2008) and fields change
  (crops, vineyards, power lines). Mitigated: the position must be confirmed by the terrain model,
  old ratings are flagged, every result states "rated by streckenflug.at YEAR, not checked by
  you", and the PO's manual pass before the competition remains planned (backlog).
- Cost €0, small effort, reversible (remove the catalogue file or this rule).

## Decision
Option B (PO, 2026-11-30, "yes, at least for now"). A landable field is usable for safety if it
has no blocking finding, a known terrain height, the PO has not marked it `unusable`, and either
1. the PO marked it `checked = yes` (unchanged), or
2. it has a streckenflug.at rating whose stated elevation agrees with the terrain model at the
   field's position within 50 m (this confirms the position) — Kat A = green (normal option),
   Kat B = yellow (usable, the catalogue's caution text is shown), Kat C = red (emergency only,
   never a planned destination).

Further rules (PO, 2026-11-30):
- An organisers' field takes the rating of the nearest catalogue field within 300 m, one to one
  (a rating is never shared by two organisers' fields; review round 1, before this ADR shipped). A catalogue
  field that no organisers' field takes is added as a landable field of its own; if an organisers'
  field lies 300 m to 1 km away, it is flagged "possible match" for the PO to look at.
- Ratings older than 2015 are used, with the finding "old rating" and the year shown.
- The height of a usable field is the terrain model at its position (PO: "if the position is
  right, use the map height"); the organisers' and the catalogue's stated heights are only used to
  confirm the position.
- A new `checked` value `unusable` lets the PO veto any organisers' field ("no" stays "not checked
  yet", the default for every new field).
- The rating does not resolve duplicates: ADR-0009 (the PO checks one entry) still applies.

## Consequences
- Spec 003 gains AC9-AC11; `landables_for_safety` returns the basis of each field (PO check or
  rating) and its rating colour; the guardrail test is unchanged (the filter stays in one
  function).
- The catalogue file stays in `data/inbox/streckenflug-*/` (git-ignored) because of its terms; it
  is never committed and never part of an export for others. Enforced by `.gitignore`
  (`/data/inbox/streckenflug-*/`, `*.cupx`) and by the guardrail
  `tests/guardrails/test_no_flight_data_in_git.py`, which this ADR extends (review round 1,
  before it shipped): no `.cupx` and no `streckenflug-*/` path is ever tracked.
- Catalogue-only fields are not yet in `landables/checked.csv`, so the PO cannot veto them yet;
  that comes with the manual pass before the competition (backlog B-034).
- `.claude/rules/python-src.md` ("only landables the PO has marked as verified") is updated to
  point to this ADR.
