---
name: architecture
description: Choose and evolve the application architecture, stack and hosting proportional to the project's scale tier, budget and compliance — golden-path stacks for web apps, mobile apps, APIs, internal tools, SaaS with payments, business apps and libraries, plus structure and boundaries. Use during kickoff, when adding major components, integrations, or when performance/scale needs change.
---

# Architecture

## Principles
1. **Proportionality**: choose the simplest architecture that meets the brief's scale tier,
   availability need, and compliance. Complexity is a cost the PO pays forever.
2. **Boring, well-supported technology** over novelty: large community, long-term support,
   good docs, many developers available to hire later.
3. **One language end-to-end** when practical (fewer skills to maintain).
4. **Modular monolith first.** Split into services only with a concrete reason (independent
   scaling, team boundaries, compliance isolation) recorded in an ADR.
5. **Managed services over self-hosting** for databases, auth, email, storage — unless budget,
   data-residency or the PO's preference says otherwise.
6. **Clear boundaries**: UI → application/use-cases → domain → infrastructure (DB, external APIs).
   Business rules never live in UI components or controllers.
7. **Design for replaceability** at vendor edges (payments, email, AI, storage) via small adapters.

## Scale tiers (from the brief)
| Tier | Users | Typical setup | Rigor |
|---|---|---|---|
| 0 Personal | 1 / library | local or free tier, SQLite or files, no staging | tests + lint + secret scan |
| 1 Small | ≤ ~1k | single app + managed Postgres, preview deploys, daily backups | + e2e on core flows, error tracking |
| 2 Growing | 1k–100k | + staging, background jobs, CDN, caching, monitoring/alerts | + load test key flows, restore drills |
| 3 High | 100k+ | + horizontal scaling, queues, read replicas, multi-AZ, SLOs | + capacity planning, chaos/DR tests |

## Golden-path stacks (defaults; present alternatives per decision protocol)
See `stacks.md` in this skill folder for details, alternatives and when to deviate.

| Project type | Default recommendation |
|---|---|
| Web app / SaaS | TypeScript, Next.js (App Router), PostgreSQL + Drizzle or Prisma, Tailwind + accessible component library, Playwright |
| SaaS with payments | Web app stack + Stripe (Billing/Checkout/Customer Portal) + webhooks verified + idempotency |
| Business app (heavy backend + frontend) | Option A: TypeScript monorepo — Next.js/React frontend + NestJS backend + PostgreSQL. Option B: Python FastAPI/Django backend + React frontend. Option C: .NET (ASP.NET Core) or Java (Spring Boot) when enterprise integration/hiring requires it |
| Basic backend API | TypeScript + Fastify/Hono, or Python + FastAPI; PostgreSQL; OpenAPI spec as contract |
| Internal tool | Web app stack with company SSO; or a low-code admin (e.g. Refine / React-Admin) over the API |
| Mobile app | React Native with Expo (EAS Build/Updates), TypeScript; backend from the API stack or a BaaS (Supabase/Firebase) for Tier 0–1 |
| Library / CLI (Tier 0) | TypeScript (npm) or Python (uv + PyPI); strict types, unit tests, semantic versioning |

## Hosting (recommend per project; always with cost estimate)
- **Tier 0**: local / GitHub Pages / free tiers (Vercel Hobby, Cloudflare, Fly free allowances).
- **Tier 1**: Vercel / Netlify / Render / Railway / Fly.io + managed Postgres (Neon, Supabase, the
  platform's own). EU data → choose EU regions or EU providers (Hetzner, Scaleway, OVH) as options.
- **Tier 2–3**: AWS / GCP / Azure (managed containers, managed DB, CDN), infrastructure as code
  (Terraform/OpenTofu or the cloud's CDK). Also consider a PaaS until a concrete limit is hit.
Note commercial-use restrictions on hobby/free plans (e.g. some forbid commercial use).

## Architecture checklist for every significant change
- Data model: ownership of each table, tenant isolation (multi-tenant SaaS: every query scoped
  by tenant; enforce in one place, ideally plus database row-level security).
- API contracts: versioned, validated with schemas (Zod / Pydantic), documented (OpenAPI).
- Failure modes: timeouts, retries with backoff, idempotency for payments/webhooks/jobs.
- Long work → background jobs, not request handlers.
- Configuration via environment variables; no environment-specific code paths.
- Record the decision in an ADR.
- Keep the executable guardrails in step (`executable-guardrails.md`): a new module gets its
  boundary rules, a new route its authorization-matrix row, a new list page its query budget.
