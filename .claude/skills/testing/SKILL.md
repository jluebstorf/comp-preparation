---
name: testing
description: Testing strategy and standards — mapping acceptance criteria to automated tests, the test pyramid, unit/integration/e2e/accessibility tests, test data, regression tests for bugs, coverage expectations per scale tier, and anti-patterns. Use when writing or reviewing tests, fixing bugs, or setting up the quality gate.
---

# Testing

## Rules
1. **Every acceptance criterion has at least one automated test**, named after the behaviour
   (`"member can invite a colleague by email"`), so a failing test is understandable.
2. **Bug fix = regression test first**: write a test that fails because of the bug, then fix.
3. **Never** delete, skip, `.only`, xfail or weaken assertions to get green. If a test is wrong,
   explain why to the PO in the report and fix the test properly.
4. Tests are deterministic: no real network to third parties (use fakes/mocks at the adapter
   boundary), fixed clocks, seeded random data, isolated database per test run.
5. Tests must run via `scripts/verify` and in CI.

## Pyramid (proportional to tier)
- **Unit** (many, fast): domain logic, validation, calculations, permission rules.
- **Integration** (some): API endpoints with a real test database, repositories, webhooks.
- **End-to-end** (few, critical): signup/login, the core value flow, payment, admin actions —
  Playwright for web, Maestro/Detox for mobile. Tier ≥ 1.
- **Accessibility**: axe checks inside e2e tests on key screens.
- **Security tests**: authorization tests (user A can't access B's data), input validation edges.
- **Performance** (Tier ≥ 2): load test critical endpoints (k6) against expected peak × 2.

## Executable guardrails
Architecture boundaries, the authorization matrix, security rules, query budgets and oracle
(golden) tests turn rules into tests; see `.claude/skills/architecture/executable-guardrails.md`.
They are created at kickoff and run in `scripts/verify`. A failing guardrail test means the code
is wrong, not the test; changing one requires an ADR.

## Coverage guidance
Coverage is a signal, not a goal. Defaults: Tier 0 ≥ 60%, Tier 1 ≥ 70%, Tier 2+ ≥ 80% lines on
domain/application code, 100% of acceptance criteria and permission rules. Configure the threshold
in the test runner so the gate fails below it. Never lower an existing threshold without an ADR.

## Good tests
Arrange–Act–Assert, one behaviour per test, test public behaviour not internals, meaningful
fixture names, factories over giant fixture files, test the unhappy paths.

## Reporting
In feature reports, list each acceptance criterion with the test that covers it and its status.
