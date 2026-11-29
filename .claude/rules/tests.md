---
paths:
  - "tests/unit/**"
  - "tests/guardrails/**"
---

# Tests

Full rules: skill `testing`.

- Every change comes with a test that fails without it; a bug fix starts with the failing case.
- Named after the behaviour (`min_safe_height_ignores_unverified_landables`), Arrange–Act–Assert.
- Safety calculations (polar, reach, minimum heights) get **oracle tests** with hand-checked
  numbers; a changed expected value needs a reason in the PR.
- Test data is synthetic or anonymised: no real pilot names or real IGC files in `tests/`.
- Never skip, loosen or delete a test to get green; never lower the coverage threshold (85%).
- Guardrail tests (`tests/guardrails/`) are changed only with an ADR.
