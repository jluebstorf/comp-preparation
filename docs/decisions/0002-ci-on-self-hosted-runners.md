# 0002 · CI runs on self-hosted runners by default

- **Status**: Accepted
- **Date**: 2026-11-06
- **Decided by**: Product Owner

## Context
The template's CI jobs asked for GitHub-hosted runners (`ubuntu-latest`). On the Product Owner's
private repositories those jobs failed without starting, while their own self-hosted runner (a Mac)
sat idle, because a job only goes to a runner whose labels match its `runs-on`.

## Options considered
- **Self-hosted** (`runs-on: self-hosted`): uses the PO's own machine, no Actions minutes; each new
  repository needs a runner registered to it, and the secret scan needs Docker there.
- **GitHub-hosted** (`ubuntu-latest`): nothing to maintain; uses Actions minutes, which may be
  unavailable for private repositories.
- **Configurable** (`${{ vars.CI_RUNNER || 'ubuntu-latest' }}`): either, per repository variable;
  slightly less obvious.

## Decision
Self-hosted for now. `/kickoff` asks per project and switches to `ubuntu-latest` if the PO prefers.

## Consequences
- Each repository created from the template needs a self-hosted runner registered to it (on a
  personal account a runner belongs to one repository), running, with Docker available.
- Workflow steps must work on the runner's OS (macOS on ARM today).
- Revisit when GitHub-hosted minutes are available or several projects share runners (then the
  configurable option is worth it).
