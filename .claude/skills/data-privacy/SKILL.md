---
name: data-privacy
description: Data modelling, migrations and privacy-by-design — personal data inventory, minimisation, retention and deletion, export, consent, encryption, backups, and GDPR-style data subject rights. Use when designing data models, storing personal or sensitive data, adding analytics/tracking, migrations, or integrating third parties that receive user data.
---

# Data & privacy

## Data modelling
- Every table/collection has an owner module, primary key, `created_at`/`updated_at`, and (for
  multi-tenant apps) a tenant key with an index.
- Constraints in the database (NOT NULL, unique, foreign keys, checks), not only in code.
- Money as integer minor units (cents) + currency code; timestamps in UTC; never floats for money.
- Soft delete only when there's a reason (audit/undo); remember deletion obligations.

## Migrations
- Every schema change is a committed, reviewed migration. Must be **reversible** or have a
  documented rollback.
- Zero-downtime pattern for live apps: expand (add new) → migrate data → switch code → contract
  (remove old) in a later release.
- Destructive changes (drop column/table, delete data) require an ADR and PO approval, and a fresh
  backup.

## Privacy by design
1. **Inventory**: maintain `docs/product/data-inventory.md` — what personal data, why (purpose),
   legal basis, where stored, who receives it (sub-processors), retention period.
2. **Minimise**: collect only what a feature needs. Ask the PO when a field isn't clearly needed.
3. **Retention**: define how long data is kept; implement automatic cleanup jobs.
4. **Rights**: users can access/export their data and delete their account (and data) — required
   by GDPR and by app stores for apps with accounts.
5. **Consent**: non-essential cookies/analytics/marketing only after opt-in (EU). Prefer
   privacy-friendly analytics (e.g. Plausible, self-hosted, or cookieless) to avoid banners.
6. **Third parties**: each sub-processor needs a data processing agreement (DPA); check data
   region and transfer mechanism (EU → US: Data Privacy Framework/SCCs). Tell the PO.
7. **Security**: encryption in transit (TLS) and at rest (managed DB default); field-level
   encryption for highly sensitive data; restrict production data access; no production personal
   data in development or tests — use generated data.
8. **Logs**: no passwords, tokens, full card numbers, health data; mask emails/IDs where possible.

## Backups (Tier ≥ 1)
Automated daily backups (point-in-time recovery at Tier 2+), retention matching the brief, stored
separately from the primary, **restore tested** at least once before launch and periodically.

## Breach readiness
Know who to tell and how fast (GDPR: authority within 72h when there's risk to people). Keep a short
incident procedure in `docs/incidents/README.md` for live apps with personal data.
