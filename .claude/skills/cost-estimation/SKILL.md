---
name: cost-estimation
description: Estimate and control running costs — hosting, database, auth, email, storage, monitoring, payments fees, app store fees, AI/API usage — per scale tier and budget, including free-tier limits, usage-based billing risks and spending alerts. Use when recommending stacks, services or architecture changes, and in status reports.
---

# Cost estimation

Cost is a guardrail concern: every option presented to the PO includes cost.

## How to estimate
1. Take the scale tier, expected users, requests/day, storage and emails/month from the brief
   (ask if missing; give a reasonable assumption and state it).
2. List every service with its pricing model: fixed plan, per seat, usage-based, % fee.
3. Give **one-off** costs (developer accounts, domains, design assets) and **monthly** costs at
   (a) launch and (b) the expected size in 12 months.
4. Mark free-tier limits and what happens when exceeded (paused vs. billed). Note commercial-use
   restrictions on free/hobby plans.
5. Prices change: say "approx., verify at <provider pricing page>" and never invent precise
   figures. When internet access is available, check current pricing pages.

## Typical cost drivers to always mention
- Usage-based billing surprises: serverless function invocations, bandwidth/egress, image
  optimisation, database compute autoscaling, AI tokens, SMS.
- Per-seat SaaS (auth providers, monitoring) growing with users.
- Payment fees (percentage + fixed per transaction) and app store commission on digital goods.
- Mandatory one-offs: Apple Developer Program (yearly fee), Google Play (one-time), domains.

## Controls (always set up for Tier ≥ 1)
- Budget alerts at the provider (e.g. 50% / 80% / 100% of the PO's monthly budget).
- Spending caps or hard limits where the provider supports them.
- Rate limiting and per-user quotas for expensive operations (AI, file processing, SMS).
- Review actual vs. estimated cost in `/status` and `/audit`.

## Presenting cost
Simple table: service · what for · launch cost/month · 12-month cost/month · notes. Total at the
bottom, compared with the PO's budget from the brief.
