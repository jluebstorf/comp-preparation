# 0001 · Use the vibe-templater workflow and guardrails

- **Status**: Accepted
- **Date**: (template default)
- **Decided by**: Template default

## Context
The Product Owner has limited technical background and relies on the agent for all engineering.
Instructions alone are not reliable enough, so critical rules need deterministic enforcement.

## Decision
- The agent follows `CLAUDE.md`: clarify → confirm → plan → build → verify → review → report.
- Significant decisions (guardrail concerns) are presented as options with a reasoned recommendation.
- Hard guardrails are enforced by Claude Code hooks (`.claude/hooks/`), permission rules
  (`.claude/settings.json`), the single quality gate (`scripts/verify`), and CI
  (`.github/workflows/ci.yml`).
- Work is tracked in `backlog/BACKLOG.md`; decisions in `docs/decisions/`; specs in `docs/specs/`.

## Consequences
Slightly slower for trivial changes; much lower risk of misunderstandings, insecure code,
leaked secrets and broken releases. Changing any guardrail requires a new ADR.
