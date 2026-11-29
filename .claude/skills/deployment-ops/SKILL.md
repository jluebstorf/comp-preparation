---
name: deployment-ops
description: Deployment strategies and operations — environments, CI/CD pipelines, preview deployments, branch protection, secrets management, infrastructure as code, monitoring, logging, alerting, backups, rollback, and incident handling, proportional to scale tier. Use when setting up hosting, CI/CD, releases, monitoring, or responding to production issues.
---

# Deployment & operations

## Environments
| Tier | Environments |
|---|---|
| 0 | local (+ optional single deployment) |
| 1 | local, preview per pull request, production |
| 2–3 | local, preview, staging (production-like), production |

Same build artefact promoted through environments; differences only in configuration.

## CI/CD
- CI on every push/PR: `scripts/verify` + secret scan (`.github/workflows/ci.yml`). Dependency
  review is optional and off by default (ADR-0003); enable it with the repository variable
  `DEPENDENCY_REVIEW=true` on public repositories or with GitHub Advanced Security.
- CD: merge to `main` → deploy to staging/preview automatically; production deploy only via the
  `/release` process with PO approval (manual approval gate / protected environment in GitHub).
- Pin third-party GitHub Actions to a full commit SHA (version in a comment); minimal `permissions:`.
- Deployment credentials only as GitHub encrypted secrets / OIDC federation to the cloud (preferred
  over long-lived keys).

## Branch protection (guide the PO through this in GitHub settings)
Settings → Branches (or Rules → Rulesets) → add rule for `main`:
require a pull request before merging, require status checks to pass (select the CI jobs), block
force pushes, block deletions. Optionally require approval from the PO.
Also: Settings → Code security → enable Dependabot alerts, Dependabot security updates and secret
scanning with push protection.

## Strategies
- PaaS (Vercel/Render/Fly/Railway): git-based deploys, instant rollback to previous deployment.
- Containers (Tier 2+): Docker image built in CI, rolling or blue-green deploys, health checks
  gate traffic.
- Mobile: EAS Build → TestFlight / Play internal testing → staged rollout; EAS Update for
  JS-only fixes (respect store rules).
- Database migrations run as a separate, logged step before the new code goes live
  (expand/contract for zero downtime).
- Feature flags for risky features, so they can be turned off without redeploying.

## Observability (Tier ≥ 1)
- Error tracking (e.g. Sentry) with release tagging; source maps uploaded privately.
- Structured JSON logs with request IDs; no secrets/PII.
- Uptime check on `/health`; alerts to the PO's email/phone for downtime and error spikes.
- Tier 2+: metrics dashboards (latency, error rate, saturation), SLOs, on-call expectations
  agreed with the PO.

## Backups & disaster recovery
Daily automated backups (PITR at Tier 2+), offsite copy, documented and **tested** restore,
recovery time / data-loss targets agreed with the PO in the brief.

## Incidents
1. Mitigate first (roll back, disable the feature flag, scale up).
2. Tell the PO plainly: impact, users affected, status, next update time.
3. Afterwards: short blameless note in `docs/incidents/YYYY-MM-DD-title.md` (what happened, why,
   fix, prevention) and backlog items for prevention.

## Infrastructure as code (Tier 2+)
Terraform/OpenTofu or the cloud's CDK in `infra/`, reviewed like code, applied through CI, state
stored remotely with locking. No click-ops for production resources.
