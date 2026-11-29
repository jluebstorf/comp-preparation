---
paths:
  - "docs/**"
  - "backlog/**"
  - "CHANGELOG.md"
  - "README.md"
---

# Docs and backlog

- The Product Owner reads these: plain language first, technical detail after.
- **Backlog**: the PO owns the order. Never reorder unless asked; never delete items (move to Done
  with "(dropped: reason)"); IDs `B-NNN` are never reused.
- **ADRs**: an accepted decision is never edited; write a new ADR that supersedes it.
- **Specs**: only the PO confirms a spec; record the date in its Status line.
- Docs change in the same commit as the behaviour they describe (`docs-freshness` checks this).
