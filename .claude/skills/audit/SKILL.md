---
name: audit
description: Run a full health audit of the application — security, dependencies and licences, test quality, performance, accessibility, privacy, operations readiness, documentation and tech debt — and report findings by severity in plain language with recommended fixes added to the backlog. Use when the user says /audit, before a major release or launch, or periodically for live apps.
---

# Audit

Run the checks below. Use the reviewer subagents in parallel for depth (`security-reviewer`,
`qa-reviewer`, `architecture-reviewer`, `ux-reviewer`, `silent-failure-hunter`), giving each the whole codebase scope and the
brief. Verify findings yourself before reporting — no speculative findings. Each reviewer runs
once (an audit has no fix rounds; fixes become backlog items and go through `/feature`). These
runs count toward the session's review limit (ADR-0004).

## Checklist
1. **Quality gate**: `scripts/verify` passes; CI is green on `main`.
2. **Security** (`security` skill): OWASP Top 10 walk-through, authz on every endpoint, secrets
   in code/history (run the secret scanner), security headers, CORS, rate limiting, session/cookie
   flags, file upload handling, admin surfaces.
3. **Dependencies**: known vulnerabilities (stack audit tool), outdated majors, abandoned packages,
   licence compatibility (flag GPL/AGPL in closed-source SaaS, unknown licences). This is the
   licence check while CI dependency review is off (ADR-0003): list all dependency licences
   with the stack's tool (e.g. `npx license-checker --summary`, `uvx pip-licenses`).
4. **Tests**: every spec's acceptance criteria covered; coverage trend; flaky tests; missing e2e
   test for critical flows (signup, login, payment, core action).
5. **Performance**: slow queries / missing indexes, N+1 queries, bundle size, image optimisation,
   caching, cold start. Compare to the scale tier in the brief.
6. **Design & accessibility**: run the `design-audit` skill (automated crawl with axe on every
   screen, phone and desktop, plus manual keyboard checks).
7. **Privacy & compliance** (`data-privacy`, `compliance`): data inventory up to date, retention,
   deletion/export, consent, privacy policy matches reality, region requirements met.
8. **Operations** (`deployment-ops`): backups exist **and a restore was tested**, monitoring and
   alerts, error tracking, logs without personal data/secrets, rollback procedure documented.
9. **Cost**: actual vs. budget; idle resources; tier right-sizing.
10. **Docs**: run the `docs-freshness` skill (README, ADRs, specs, `.env.example`, CHANGELOG,
    agent rules).
11. **Executable guardrails**: architecture, authorization-matrix, security-rule and query-budget
    tests exist, cover every module/route/list page, and haven't been loosened (git log on them).

## Report
Write `docs/audits/YYYY-MM-DD-audit.md` and present to the PO:
- Overall verdict: 🟢 healthy / 🟡 needs attention / 🔴 action required.
- Findings grouped by severity: **Critical** (fix before anything else), **High**, **Medium**,
  **Low** — each with plain-language impact ("someone could see other customers' invoices"),
  evidence (file/line), and recommended fix with size.
- Add every Critical/High finding to the top of `backlog/BACKLOG.md` Next (tag `risk:`), and ask the
  PO to confirm the priority. Medium/Low go to Later.
