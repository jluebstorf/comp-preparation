---
name: kickoff
description: Start a brand-new application from this template. Runs a structured interview with the Product Owner (goals, users, scale, budget, compliance, platforms), writes the product brief, recommends a stack and hosting with options, and sets up the repository, quality gate and CI. Use when the user says /kickoff, "I want to build an app", "start a new project", or when docs/product/brief.md is still the empty template.
---

# Kickoff — from idea to a running, guarded project

Goal: by the end, the PO has confirmed a **product brief**, chosen a **stack and hosting** from
reasoned options, and the repository contains a working skeleton whose `scripts/verify` and CI
pass. Nothing is built before the brief is confirmed.

Talk in plain language. Ask in **rounds** (max ~5 numbered questions per round). Offer examples and
a default for every question so the PO can answer quickly. Skip questions already answered.

## Round 1 — The idea
1. In one or two sentences, what should the app do, and for whom?
2. What problem does it solve today / how do people solve it now?
3. What does success look like in 3 months? (e.g. "my team stops using the spreadsheet")
4. Do you have examples of apps you like (look, feel, or features)?
5. Is there a deadline or event this needs to be ready for?
6. **What is the worst thing this app could ever do?** (e.g. charge a customer twice, show one
   client's data to another, lose a day of work). And the second worst? These steer every later
   decision and become the app's top guardrails.

## Round 2 — Users & platforms
1. Who are the users? (just you / your team / your customers / the public) — are there different
   roles (e.g. admin, member, guest)?
2. **Expected scale** — how many users in year one, and how many at the same time? Use the tiers:
   - **Tier 0 – Personal**: only you, or a library/script for yourself.
   - **Tier 1 – Small**: up to ~1,000 users, low concurrency (internal tools, niche apps).
   - **Tier 2 – Growing**: 1,000–100,000 users, real business dependency.
   - **Tier 3 – High scale**: 100,000+ users or high traffic spikes.
3. Platforms: web (desktop/mobile browser), native mobile app (iOS/Android), API only, library,
   command-line tool?
4. Does it need to work offline?
5. Languages for the app's users (UI languages)? And which language should *I* speak with you in?
   (default: English)

## Round 3 — Data, integrations, money
1. What information will the app store? Does any of it identify people (names, emails, addresses),
   or is it sensitive (health, financial, children's data, location)?
2. Do users need to log in? How? (email+password, Google/Microsoft login, company SSO, magic link)
3. Will the app take payments? One-off, subscriptions, marketplace (paying other people)?
4. Which other systems must it talk to? (e.g. email sending, calendar, CRM, ERP, AI models)
5. Are there files/images/video users upload?

## Round 4 — Constraints & compliance (always ask; do not assume)
1. Where are your users and your company located? (determines GDPR, CCPA, etc.)
2. Any industry rules? (health — HIPAA/medical data, finance, education, government,
   accessibility obligations like the European Accessibility Act)
3. Must data stay in a specific region (e.g. EU only)?
4. **Budget**: what monthly running cost is acceptable? (e.g. €0 hobby, <€25, <€100, <€500, more)
5. Availability: what happens if the app is down for an hour? (annoying / costs money / critical)

## Round 5 — Operations & ownership
1. Do you already have accounts with any providers (GitHub, Vercel, AWS, Azure, Google Cloud,
   Hetzner, Stripe, Apple/Google developer accounts)? Do you own a domain?
2. Who will maintain the app long-term — only you with Claude, or might developers join?
3. How should you test new features before users see them? (default: preview link per change +
   staging environment for Tier ≥ 1)

## Step 6 — Write and confirm the brief
Fill `docs/product/brief.md` completely (keep its headings). Include a **"Guardrail profile"**:
scale tier, budget, compliance list, data sensitivity, availability need, and the **worst and
second-worst outcome**. Then show the PO a short
summary and ask: *"Is this correct? Anything missing or wrong?"* Iterate until confirmed.

Also seed `backlog/BACKLOG.md` with the features mentioned during the interview (use the
`backlog` skill), grouped into a proposed **MVP** (smallest useful version) and later items.
Ask the PO to confirm the MVP cut.

## Step 7 — Stack & hosting decision
Load the `architecture` and `cost-estimation` skills. Present **2–3 options** using the decision
protocol (CLAUDE.md §5) — each with benefits, risks, monthly cost estimate for the PO's scale tier,
effort, lock-in, and a reasoned recommendation. Separate decisions where useful:
1. Application stack (language/framework, database)
2. Hosting & deployment
3. Authentication provider (if login needed)
4. Payments provider (if payments needed — load `payments`)

Record each choice as an ADR in `docs/decisions/` (use the template there).

## Step 8 — Setup (only after the PO confirmed brief + stack)
1. Scaffold the project with the official generator of the chosen framework where one exists.
2. Configure: formatter, linter, strict type checking, test runner, (e2e test runner for UIs).
3. **Replace `scripts/verify`** with the real quality gate for this stack. It must run, in order:
   format check → lint → type check → unit/integration tests → dependency vulnerability audit.
   It must exit non-zero on any failure. Keep the header comment.
4. Ask the PO which CI runner to use: their own self-hosted runner (template default, ADR-0002;
   needs a runner registered to the new repository, with Docker) or GitHub-hosted (`ubuntu-latest`,
   uses Actions minutes). Then update `.github/workflows/ci.yml` setup steps for the stack (runtime
   install + caching) so they work on that runner's OS (on a self-hosted Mac, prefer the machine's
   own tools or installers that write to the user's folders, e.g. setup-uv, over actions that
   expect GitHub's runner layout, such as setup-python); keep
   the secret scan and dependency review jobs. Make sure `scripts/verify` includes the stack's
   dependency audit: it is the vulnerability check while dependency review is off (ADR-0003).
   If the repository is public, offer to turn dependency review on (README, "Optional:
   dependency review").
   Every GitHub Action you add is pinned to a full commit SHA with the version in a comment
   (look it up with `git ls-remote --tags https://github.com/<owner>/<action>`; never invent one).
5. Update `.github/dependabot.yml` with the stack's package ecosystem.
6. Create `.env.example` with every needed variable (placeholders only). Ensure `.gitignore`
   covers `.env*` (except `.env.example`), build output and dependencies.
7. Add a health check (`/health`) for anything that runs as a server.
8. **Executable guardrails** (read `architecture/executable-guardrails.md`): create the
   architecture boundary test, the authorization matrix test (fails on unlisted routes), the
   security rules test and, for list pages, query budgets; plus golden/oracle tests if the app
   calculates money, scores or legal values. Tie each to the "worst outcome" from the brief. Add
   them to `scripts/verify`.
9. **Path-scoped rules**: copy the fitting templates from `rule-templates/` into `.claude/rules/`,
   with the project's real paths, tools and test file names.
10. **Design system** (any UI): load `design-system`; create `docs/design.md`, tokens, base
    components and the catalogue page; add the audit crawl from `design-audit` (tagged, not in
    the normal gate).
11. **Coder agents**: generate 1–2 stack-specific coder agents in `.claude/agents/` from
    `developer.md` (e.g. `web-developer`, `api-developer`, or a specialist for the riskiest area
    such as `billing-developer`), naming the real folders, commands and rules they must read.
12. Write a first test that proves the skeleton runs, run `scripts/verify`, and make it pass.
13. Update `README.md` "Your application" section: what it is, how to run, test, deploy.
14. Add a `CHANGELOG.md` entry "Project initialised".
15. If the PO wants human-friendly protections, guide them step by step (with screenshots-level
    clarity) to enable GitHub branch protection on `main` (require PR + CI passing). See
    `deployment-ops` skill, section "Branch protection".

## Step 9 — Hand-off report
Tell the PO: what was set up, how to see it running, what was decided (link ADRs), what the
monthly cost estimate is, and the proposed first backlog item to build. Ask what to do next.

## Rules
- Never pick the stack silently. Never start building features during kickoff unless asked.
- If the PO says "you decide", still present the recommendation with reasoning and ask for a
  quick "OK" — they must know what they are getting.
- For Tier 0 (personal / library), keep it light: fewer rounds, no staging, minimal hosting. Say
  explicitly which questions you skip and why.
