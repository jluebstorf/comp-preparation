---
name: code-quality
description: Clean code conventions for all stacks — structure, naming, typing, error handling, small functions, dependency hygiene, comments, commits and pull requests. Use whenever writing or refactoring code.
---

# Code quality

## Structure
- Organise by **feature/domain** (e.g. `billing/`, `teams/`), not by technical type only.
- Layers: UI → application (use cases) → domain (business rules) → infrastructure (DB, APIs).
  Dependencies point inward; domain code has no framework or database imports.
- One responsibility per module/function. Prefer functions < ~40 lines, files < ~300 lines; split
  when they grow.
- No dead code, no commented-out code, no duplicated business rules (single source of truth).

## Naming & readability
- Names say *what* and use the PO's domain language (from the brief/specs) consistently.
- Booleans read as questions (`isActive`, `hasPaid`). Avoid abbreviations.
- Comments explain *why*, not *what*. Public functions/modules get a short doc comment.

## Types & validation
- Strict typing on (`strict: true`, mypy/pyright strict-ish). No `any`/untyped escapes without a
  comment explaining why.
- Validate at the boundaries (HTTP, queue, file, env vars) into typed domain objects.
- Configuration: parse and validate env vars at startup; fail fast with a clear message.

## Errors
- Never swallow errors. Handle expected failures explicitly (Result types or typed errors); let
  unexpected ones reach a central handler that logs and returns a safe message.
- Time-outs and retries (with backoff) for all network calls.

## Dependencies
- Add a dependency only if it saves substantial effort; check maintenance activity, downloads,
  open security issues, licence. Prefer the platform's standard library.
- Commit lockfiles. Never vendor-patch node_modules.

## Git
- Conventional Commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`, `ci:`.
- Small, focused commits; each one builds and passes tests.
- Pull requests: use the template; describe what/why, how tested, guardrail impact, screenshots
  for UI.

## Formatting
Automatic formatter + linter configured in the repo and enforced by `scripts/verify` and the
format hook. Don't hand-format; don't argue with the formatter.
