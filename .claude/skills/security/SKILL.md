---
name: security
description: Secure-by-default engineering rules and review checklist — authentication, authorization, input validation, secrets, OWASP Top 10, API security, headers, dependencies, file uploads, logging, and threat modelling. Use when building or reviewing anything that handles users, data, input, APIs, payments, uploads, or infrastructure.
---

# Security

## Non-negotiables
- **Authorization on the server for every request.** Check *who* the user is and *whether they may
  access this specific record* (prevent IDOR: never trust IDs from the client). Deny by default.
- **Validate all input on the server** with schemas (type, length, format, allowed values).
  Client-side validation is UX only.
- **No raw string-built SQL/shell/HTML.** Use parameterised queries / ORM, avoid shell calls with
  user input, rely on framework auto-escaping; never use `dangerouslySetInnerHTML`/`eval` with user
  data.
- **Secrets** only in environment variables / secret stores. Never in code, logs, client bundles
  (beware `NEXT_PUBLIC_`/`VITE_` prefixes), error messages or URLs.
- **Passwords**: prefer a managed auth provider. If self-hosted: Argon2id/bcrypt, rate-limited
  login, MFA option, secure reset tokens (single use, short expiry).
- **Sessions/cookies**: `HttpOnly`, `Secure`, `SameSite=Lax` (or Strict), rotate on login,
  server-side invalidation on logout. CSRF protection for cookie-based auth.
- **Transport**: HTTPS everywhere, HSTS.
- **Headers**: Content-Security-Policy, X-Content-Type-Options, Referrer-Policy,
  frame-ancestors/X-Frame-Options, Permissions-Policy.
- **CORS**: explicit allowlist, never `*` with credentials.
- **Rate limiting** on login, signup, password reset, expensive and public endpoints.
- **Least privilege**: database users, cloud IAM roles, API keys scoped to what's needed.
- **Dependencies**: lockfile committed, vulnerability audit in `scripts/verify` and CI, Dependabot.
- **Errors**: generic messages to users; details only in server logs (without secrets/PII).

## File uploads
Validate type by content (not just extension), limit size, store outside the web root / in object
storage with private access and signed URLs, randomise names, scan for malware at Tier ≥ 2 or for
untrusted public uploads, strip image metadata (location!) when privacy-relevant.

## Multi-tenancy (SaaS / business apps)
Every query scoped by tenant/organisation in one central place; add database row-level security
where supported; tests that prove user A cannot read/modify tenant B's data.

## Webhooks & integrations
Verify signatures, check timestamps (replay), process idempotently, least-privilege API keys,
time-outs on outbound calls, never forward raw upstream errors to users.

## AI features (if the app calls LLMs)
Treat model output as untrusted input; protect against prompt injection (no secret or tool access
from user-controlled content without checks); don't send personal data to providers without a
legal basis/DPA; cap tokens and costs per user.

## Threat model (for significant features)
Briefly answer: What are we protecting (assets)? Who might attack (anonymous user, other
customer, insider)? How (entry points)? What stops them (controls)? What's left (residual risk →
tell the PO)?

## OWASP Top 10 quick review
Broken access control · Cryptographic failures · Injection · Insecure design · Security
misconfiguration · Vulnerable components · Identification & auth failures · Software/data
integrity failures (unsigned updates, CI tampering) · Logging & monitoring failures · SSRF.

## Explaining security to the PO
Describe risk as concrete impact ("a customer could download another customer's invoices") and
likelihood, never as jargon alone.
