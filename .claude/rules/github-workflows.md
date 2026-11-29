---
paths:
  - ".github/**"
---

# CI and GitHub configuration

These files are guardrails ([ADR-0001](../../docs/decisions/0001-use-vibe-templater-workflow.md)).

- Never remove or weaken a job, a step, `scripts/verify`, the secret scan or the dependency review.
  (Dependency review is off by default via `vars.DEPENDENCY_REVIEW`, ADR-0003; keep the job and
  its condition, and don't switch it on or off without the PO.)
  No `continue-on-error: true`, no `|| true`, no skipped checks.
- Pin every third-party action to a **full commit SHA** with the version in a comment
  (`uses: actions/checkout@<sha> # v7.0.1`); look the SHA up, never invent one.
- Minimal `permissions:` (default `contents: read`); widen per job only when needed.
- Secrets only via `${{ secrets.X }}` or OIDC; never echo them; never in `run:` lines as literals.
- A change to CI is a change to a guardrail: explain it to the Product Owner and record it in an ADR.
