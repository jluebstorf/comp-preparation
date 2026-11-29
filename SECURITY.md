# Security Policy

## Reporting a vulnerability
Please do not open a public issue. Report privately via GitHub's
"Report a vulnerability" (Security tab → Advisories) or contact the project owner directly.

## How this project protects itself
- Secrets are never committed (agent hooks + gitleaks in CI + `.gitignore`).
- Dependencies are scanned (Dependabot alerts, the audit in `scripts/verify`; pull-request
  dependency review can be turned on, see README "Optional: dependency review").
- Every change passes the quality gate and independent security review before release.
