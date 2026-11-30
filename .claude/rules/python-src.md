---
paths:
  - "src/**"
---

# Application code (src/comp_prep)

Full rules: `docs/product/brief.md` (worst outcome), ADR-0005, skills `code-quality`, `security`.

- **Safety first** (brief §1): any number that can suggest "safe" (minimum heights, reach, margins)
  uses conservative assumptions, states them, reports the sample size, and uses only landables
  from `landables_for_safety` (PO-checked, or for now streckenflug.at-rated with a confirmed
  position: ADR-0010). Never round a safety number in the optimistic direction.
- Units are explicit in names and output (`height_m_msl`, `climb_mps`, `speed_kmh`).
- Flight logs and pilot names live only under `data/`. Only saved pages and Downloads files under
  `data/inbox/*/pages|downloads/` are tracked (ADR-0007); IGC files and derived per-pilot data are
  never committed (`tests/guardrails/test_no_flight_data_in_git.py`). Never log pilot names.
- Downloads from external sites are throttled and respect their terms (brief §6).
- Strict typing (mypy strict). No bare `except`; failures are raised or reported, never hidden.
