---
name: release
description: Prepare and ship a release — pre-flight checks, changelog, version tag, staging verification, PO approval, production deployment, post-deploy smoke test, and rollback if needed. Use when the user says /release, "deploy", "ship it", "go live", or "publish".
disable-model-invocation: true
---

# Release

Production is touched **only** with an explicit "yes, deploy" from the PO in this conversation.

## 1. Pre-flight (all must pass — stop and report otherwise)
- [ ] Working tree clean, branch up to date with `main`, CI green.
- [ ] `scripts/verify` passes locally.
- [ ] No open Critical/High findings in the backlog tagged `risk:` (or PO explicitly accepts them).
- [ ] Database migrations are reversible and were tested against a copy of production-like data.
- [ ] Required environment variables/secrets exist in the target environment (check names only —
      never print values).
- [ ] Backup of production data taken in the last 24h (Tier ≥ 1) and the restore procedure known.
- [ ] Rollback plan written down (previous version identifier + steps).

## 2. Prepare
- Determine version (Semantic Versioning: breaking → major, feature → minor, fix → patch).
- Update `CHANGELOG.md` with a user-facing summary.
- Deploy to **staging/preview** (Tier ≥ 1) and run smoke tests; give the PO the link to check.

## 3. Approval
Present to the PO: what is in the release (plain language), risks, migration impact, downtime
expectation, rollback plan. Ask: **"Deploy version X to production now?"** Wait for yes.

## 4. Deploy & verify
- Deploy using the documented pipeline (never ad-hoc commands on production servers).
- Run post-deploy smoke tests: health endpoint, login, core flow, payment flow (test mode check if
  applicable). Watch error tracking for 10–15 minutes where possible.
- Tag the release in git (`vX.Y.Z`).

## 5. If something goes wrong
Roll back immediately to the previous version, tell the PO plainly what happened and the impact,
then investigate and add a regression test before re-releasing. Write a short incident note in
`docs/incidents/`.

## 6. Report
What shipped, version, verification results, anything to watch.
