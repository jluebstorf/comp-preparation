---
paths:
  - "<migrations/**>"
  - "<prisma/**>"
  - "<drizzle/**>"
---

# Database migrations

Full rules: skill `data-privacy` (Migrations).

- Every schema change is a committed migration, reviewed, and reversible or with a written rollback.
- Live apps: expand → migrate data → switch code → contract in a later release, so the previous
  release keeps working during a deploy.
- Dropping or renaming a column/table, or deleting data, needs an ADR, the PO's approval and a
  fresh backup.
- New personal data → update `docs/product/data-inventory.md` in the same commit.
