# Golden-path stacks — details

Versions: always use the **current stable/LTS** release at setup time and verify with the official
docs. Never rely on memory for version numbers or CLI flags; check the generator's `--help`.

## 1. Web app / SaaS (TypeScript)
- **Framework**: Next.js (App Router), React, strict TypeScript.
- **UI**: Tailwind CSS + an accessible component base (shadcn/ui on Radix, or similar).
- **Data**: PostgreSQL; ORM Drizzle (SQL-close, light) or Prisma (batteries-included). Migrations
  committed to git.
- **Validation**: Zod schemas shared between client and server; validate again on the server.
- **Auth**: managed (Clerk, Auth0, WorkOS for enterprise SSO, Supabase Auth) or self-hosted
  library (Auth.js / Better Auth). Decide with the PO (cost vs. control vs. data residency).
- **Testing**: Vitest (unit/integration), Playwright (e2e + axe accessibility checks).
- **Quality**: ESLint, Prettier, `tsc --noEmit`, `npm audit --audit-level=high` (or pnpm audit).
- **Alternatives**: SvelteKit, Remix/React Router, Nuxt (Vue) when the PO or future team prefers.

## 2. SaaS with payments
- Web app stack + **Stripe**: Checkout for payment pages (keeps card data off our servers → minimal
  PCI scope, SAQ A), Billing for subscriptions, Customer Portal for self-service.
- Webhooks are the source of truth for payment state; verify signatures; handle idempotently.
- Alternatives: Paddle / Lemon Squeezy (merchant of record: they handle VAT/sales tax globally;
  higher fees, less flexibility). Recommend merchant-of-record for solo founders selling worldwide.
- See the `payments` skill.

## 3. Business app (heavy backend + frontend)
- **Option A — TypeScript monorepo** (pnpm workspaces / Turborepo): `apps/web` (Next.js or React +
  Vite), `apps/api` (NestJS), `packages/shared` (types, Zod schemas). PostgreSQL. Background jobs
  with BullMQ (Redis) or pg-boss (Postgres only).
- **Option B — Python backend**: Django (admin, auth, ORM included; great for data-heavy CRUD) or
  FastAPI (lean, typed APIs) + React frontend. Celery/RQ or Dramatiq for jobs. Ruff, mypy/pyright,
  pytest, pip-audit, uv for dependency management.
- **Option C — Enterprise**: ASP.NET Core (C#) or Spring Boot (Java/Kotlin) when the company's IT,
  integrations (Microsoft/SAP) or hiring market demands it.
- Patterns: modular monolith with domain modules, role-based access control (RBAC), audit log of
  who-changed-what, reporting via read models or a separate analytics database at Tier 2+.

## 4. Basic backend API
- TypeScript + Fastify (or Hono for edge), or Python + FastAPI.
- OpenAPI spec generated or written first; contract tests; API keys or OAuth2 client credentials;
  rate limiting; pagination; consistent error format (RFC 9457 problem details).

## 5. Internal tool
- Web app stack with company SSO (Microsoft Entra ID / Google Workspace via OIDC).
- Consider an admin framework (Refine, React-Admin) or Django admin for CRUD-heavy tools.
- Usually Tier 1; still needs authz, audit log and backups.

## 6. Mobile app
- React Native + Expo (managed workflow), TypeScript, Expo Router, EAS Build and EAS Update.
- Testing: Jest + React Native Testing Library; Maestro or Detox for e2e.
- Store requirements: Apple Developer Program and Google Play developer accounts (PO must own them),
  privacy nutrition labels / data safety forms, account deletion inside the app if accounts exist.
- Alternatives: Flutter (Dart); native Swift/Kotlin for heavy device integration;
  a PWA when store presence isn't needed (cheapest).
- See the `mobile` skill.

## 7. Library / CLI (often Tier 0)
- TypeScript: tsup/tsdown build, Vitest, publish to npm with provenance.
- Python: uv, Ruff, pytest, pyright/mypy, publish to PyPI with trusted publishing.
- Semantic versioning, CHANGELOG, README with usage examples, LICENSE.

## Deviating from the golden path
Allowed when the brief demands it (existing team skills, company standards, compliance, a specific
integration). Present it via the decision protocol and record an ADR.
