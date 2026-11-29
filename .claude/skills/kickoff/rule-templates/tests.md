---
paths:
  - "<**/*.test.*>"
  - "<tests/**>"
---

# Tests

Full rules: skill `testing`.

- Every change comes with a test that fails without it; a bug fix starts with the failing case.
- Named after the behaviour (`member can invite a colleague by email`), Arrange–Act–Assert.
- Real implementations over mocks; mock only what leaves the process (email, payment provider).
- Unhappy paths matter most: no permission (403/404), another tenant's id, invalid input.
- Never skip, focus (`.only`), loosen or delete a test to get green; never lower the coverage
  threshold or raise a query budget without a reason in a comment and the PR.
- Guardrail tests (`<architecture/authz/security/query-budget paths>`) are changed only with an ADR.
