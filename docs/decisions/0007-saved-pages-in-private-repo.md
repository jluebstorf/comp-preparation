# 0007 · Saved SoaringSpot pages are kept in the private repository; flight logs stay local

- **Status**: Accepted
- **Date**: 2026-11-29
- **Decided by**: Product Owner (on agent recommendation)
- **Supersedes**: the "never committed to git" rule for results pages in the brief (§5) and plan
  principle 4. ADR-0006 (manual saving, offline tool) stays in force.

## Context
The catalogue is built from SoaringSpot pages the PO saves (ADR-0006). Class names, glider names
and class make-up change from competition to competition, so rules such as "which flights count as
15 m" must be checked against the real pages. The agent works in cloud sessions that only see the
repository, so it could not see the PO's pages. The pages are public competition results, but
they contain other pilots' names (personal data).

## Options considered
### Option A: saved pages and Downloads files in the private repository; IGC files local
- Benefits: the agent can check rules against all real pages in every session; pages are small
  (a few MB in total); no extra cost.
- Risks: pilot names sit in the private repository. If it is ever made public or shared, they
  would have to be purged from git history first.
- Cost: €0. Effort: small. Reversibility: yes (history purge needed to remove fully).

### Option B: everything in the repository, IGC files too
- Benefits: flight analysis possible in cloud sessions.
- Risks: gigabytes of IGC files make git slow; Git LFS likely beyond the free quota.
- Cost: a few € per month.

### Option C: keep everything local, upload samples when needed
- Benefits: no rule change. Risks: laborious, partial view, uploads vanish between sessions.

## Decision
Option A (PO, 2026-11-29): "it is public data, not sensitive".

## Consequences
- Tracked: `data/inbox/<competition>/pages/*.html|.htm` and `data/inbox/<competition>/downloads/*`.
- Never tracked (unchanged): IGC files and other track formats anywhere, the catalogue database
  (`data/catalogue/`), any other path under `data/`, and `exports/`. The guardrail test
  `tests/guardrails/test_no_flight_data_in_git.py` enforces exactly this split.
- Still true: pilot names never appear in logs, console output, the checklist page or anything
  published. The repository must stay private; making it public needs a new ADR and a history
  purge first.
- How IGC files reach analysis in cloud sessions is decided in B-003.
