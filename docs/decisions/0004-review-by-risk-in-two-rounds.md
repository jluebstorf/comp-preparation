# 0004 · Review by risk, in at most two rounds, with a hard stop

- **Status**: Accepted
- **Date**: 2026-11-25
- **Decided by**: Product Owner (on agent recommendation)

## Context
The template's review step said "fix every blocking finding" and "re-run the reviewers that asked
for changes, until all approve", with five different severity scales across six reviewers. A
mature project built with the same approach (igc-contest-hub) found that such a rule doesn't
converge: one slice took four review rounds and about thirty reviewer runs of 40–90 minutes each.
The work that mattered was sound after round one; later rounds were details at the edges and older
problems the rule pulled in. Each fresh review finds something new, and nothing separated "blocks"
from "worth doing". That project fixed it with review by risk in at most two rounds (its ADR-008);
the hooks and automated guardrail tests were never the cause and stayed unchanged.

## Options considered
### A — Review rules only (instructions)
- Benefits: no new mechanics. Risks: instructions are followed reliably but not enforced; a
  runaway loop costs the PO hours before anyone notices.
### B — Review rules plus a hard stop enforced by a hook (chosen)
- Benefits: the rules keep reviews short; the hook guarantees they end: beyond a per-session limit
  every further reviewer run needs the PO's click. Risks: a legitimately large session asks once
  or twice. Cost: none. Reversibility: easy (the limit is a setting).

## Decision
1. **Risk tiers** (`feature/review-rules.md` §1): high risk = touches the brief's worst outcome,
   auth/permissions, personal data, payments, a migration on a live app, public API contracts,
   security/infrastructure/CI. Everything else is normal. Before going live, a model or migration
   alone is normal risk.
2. **Reviewers by tier** (§2): always code and QA review; security and architecture for high risk;
   error-handling and UX reviewers when those areas changed. Full design/accessibility audits run
   only via `/audit`.
3. **One severity scale** for every reviewer: CRITICAL, IMPORTANT, MINOR, plus "(pre-existing)".
   Only CRITICAL and IMPORTANT findings caused by the change block; the rest goes to the backlog.
4. **At most two rounds per reviewer**; round 2 re-checks only the raising reviewer's own findings
   on the fix diff. After round 2 the lead decides open IMPORTANT findings (recorded, backlogged).
   An open **CRITICAL** finding is never accepted by the lead: it goes to the PO as a decision.
   This differs from igc-contest-hub, whose technical PO lets the lead decide everything left.
5. **Hard stop**: `.claude/hooks/review_budget.py` counts reviewer runs per session; every run
   beyond `VIBE_MAX_REVIEWS_PER_SESSION` (default 12, `.claude/settings.json`) asks the PO.
6. **Tests where they pay**: targeted tests per agent, the full gate once before delivery.
7. **Small slices** that pass review in one round.
8. Unchanged: hooks, CI, executable guardrail tests, and the rule never to weaken a check.

Also adopted from igc-contest-hub in the same change: the after-edit check now covers team-mode
worktrees under `.claude/worktrees/` (it skipped them as guardrail files), worktrees and hook state
are git-ignored, and agents can't start, approve or re-run GitHub workflow runs or change
environments, secrets or variables (the PO's buttons).

## Consequences
- Fewer, shorter review runs; reports state the risk tier, rounds and what was left open and why.
- More goes to the backlog (minor and pre-existing findings); it needs regular prioritising.
- A detail at an untested edge can ship and be fixed later; CRITICAL issues never ship.
- The PO may see a confirmation when a session exceeds the review limit; that is the stop working.
