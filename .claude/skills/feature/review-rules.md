# Review rules — review by risk, in at most two rounds (ADR-0004)

Reviews protect the Product Owner from defects, but a review loop that never ends costs hours and
protects nothing more. These rules make every review end. Solo mode, team mode and `/audit` all
follow them.

## 1. Decide the risk first
Read the brief's **worst and second-worst outcome** and the confirmed spec.

**High risk** if the change touches any of:
- what could produce the worst or second-worst outcome;
- authentication, roles or permissions;
- personal or sensitive data (what is stored, shown, exported, deleted);
- payments, billing or entitlements;
- a data model change or migration **once the app is live with real users' data** (before going
  live, a model or migration on its own is normal risk; it is still a significant decision the PO
  agrees to, CLAUDE.md §4);
- a public API contract, security controls, secrets handling, infrastructure or CI.

**Normal risk**: everything else in the code.

Say which tier you chose and why, in one sentence, in the report.

## 2. Which reviewers

| Reviewer | High risk | Normal risk |
|---|---|---|
| `code-reviewer` | yes (per card in team mode) | yes (per card in team mode) |
| `qa-reviewer` | yes | yes |
| `security-reviewer` | yes | no |
| `architecture-reviewer` | yes | only for a new module, a new integration or an ADR question |
| `silent-failure-hunter` | when error handling, fallbacks, retries or error messages changed | same |
| `ux-reviewer` | when screens changed (those screens only) | same |

A full design or accessibility audit of the whole app is the `design-audit` skill's own task
(via `/audit`), never part of a feature's review.

## 3. What blocks
Every reviewer uses one scale: **CRITICAL**, **IMPORTANT**, **MINOR**, and marks findings in code
the change didn't touch as **(pre-existing)**.
- Only **CRITICAL and IMPORTANT** findings caused by this change block. They become fixes.
- **MINOR** findings go to the backlog (tag `tech-debt` or `risk:`), listed in the report.
- **Pre-existing** findings go to the backlog, unless they are CRITICAL (then tell the PO now).

## 4. At most two rounds per reviewer
- **Round 1**: the full review of the change.
- **Round 2**: only the reviewer that raised a finding re-checks **its own findings**, on the fix
  diff, running only the tests for what changed. No fresh review, no new topics.
- **After round 2**, the review is over:
  - an open **IMPORTANT** finding: you (the lead) decide to accept it for now, write down why in
    the report under "Decisions made", and add a backlog item to fix it;
  - an open **CRITICAL** finding: never accepted by you. Stop and present it to the PO with the
    decision protocol (one more focused fix round / reduce the scope / postpone the feature).
    Nothing with an open CRITICAL finding ships.
- If two reviewers disagree, decide by the rules (CLAUDE.md, ADRs, the brief) and write down why.

## 5. The hard stop
The `review_budget.py` hook counts reviewer runs per session. Beyond the limit
(`VIBE_MAX_REVIEWS_PER_SESSION` in `.claude/settings.json`, default 12) every further run asks the
PO. When it asks, the reviews are probably looping: before asking for approval, tell the PO in
plain language what is built, which findings are still open, and why another run is needed.

## 6. Tests where they pay
- Coders and reviewers run the tests for what they touched. Agents working in parallel use their
  own database, ports and temp folders, so they don't collide.
- You run the full `scripts/verify` (and the e2e suite) **once** on the integrated branch before
  delivery, not after every fix.

## 7. Slices that pass in one round
Cut work so each slice can pass review in one round: data model and its rules, the screens, and
integrations are separate slices when together they would be large. A slice that touches several
high-risk areas at once is a sign it should be split.
