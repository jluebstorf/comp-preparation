# 0003 · Dependency review is off by default

- **Status**: Accepted
- **Date**: 2026-11-06
- **Decided by**: Product Owner (on agent recommendation)

## Context
The CI job `Dependency review` (GitHub's dependency-review action) checks each pull request for
newly added packages with known vulnerabilities or disallowed licences. On the template's private
repository it failed with "Dependency review is not supported on this repository": for private
repositories GitHub offers it only with paid GitHub Advanced Security.

## Options considered
### A — Off by default, switch on per repository (chosen)
- Benefits: no cost; works on public repositories and with Advanced Security when wanted.
- Risks: no licence check on pull requests (moved to `/audit`); vulnerabilities in new packages
  are caught by the audit in `scripts/verify` instead of a PR summary.
- Cost: none. Reversibility: easy (one repository variable).
### B — Buy Advanced Security and keep it always on
- Most thorough; a monthly cost per active committer for every repository from the template.
### C — Remove the job
- Simplest; public projects lose a free check.

## Decision
The job stays in `.github/workflows/ci.yml` but runs only when the repository variable
`DEPENDENCY_REVIEW` is `true`. How to turn it on is documented in the README ("Optional:
dependency review"). Vulnerabilities are covered by the dependency audit in `scripts/verify` and
Dependabot alerts; licences by the `/audit` skill.

## Consequences
- `/kickoff` must put the stack's dependency audit into `scripts/verify`, and offers to enable
  dependency review for public repositories.
- Switching it on or off is the PO's decision.
