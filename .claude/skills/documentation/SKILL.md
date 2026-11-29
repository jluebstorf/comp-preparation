---
name: documentation
description: Documentation standards — README, architecture decision records (ADRs), feature specs, changelog, .env.example, API docs, runbooks, and plain-language summaries for the Product Owner. Use when creating or updating any documentation, after significant decisions, and at the end of every feature.
---

# Documentation

Two audiences: **the PO** (plain language, outcomes) and **future developers/agents** (precise,
technical). Keep docs next to the code, in git, and update them in the same change as the code.

| Document | Location | Updated when |
|---|---|---|
| Product brief | `docs/product/brief.md` | kickoff; when goals, scale, budget or compliance change |
| Data inventory | `docs/product/data-inventory.md` | any change to personal data stored or shared |
| Backlog | `backlog/BACKLOG.md` | continuously |
| Feature specs | `docs/specs/NNN-name.md` | before building each feature |
| ADRs | `docs/decisions/NNNN-title.md` | each significant decision (never edit an accepted ADR's decision — supersede it with a new one) |
| Changelog | `CHANGELOG.md` | each shipped change (Keep a Changelog format, user-facing wording) |
| README | `README.md` | setup, run, test, deploy steps change |
| Env vars | `.env.example` | any new configuration (placeholders, comment per variable) |
| API reference | OpenAPI file / generated docs | any API change |
| Runbook | `docs/operations/runbook.md` | Tier ≥ 1: deploy, rollback, restore, rotate secrets, common incidents |
| Audits / incidents | `docs/audits/`, `docs/incidents/` | after each audit/incident |

## Writing rules
- Start with the purpose in one sentence. Use headings, short paragraphs, lists, tables.
- Commands are copy-pasteable and tested. Mention prerequisites and expected output.
- Code comments explain *why*; docs explain *how to use* and *why it's designed this way*.
- A new developer should be able to run the project from the README in under 30 minutes.
