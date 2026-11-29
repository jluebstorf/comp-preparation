---
name: backlog
description: Manage the Product Owner's backlog in backlog/BACKLOG.md — add wishes, show the backlog, reprioritise, split large items, and mark progress. Use when the user says /backlog, "add this to the backlog", "what's next", "move X up", "prioritise", or mentions a wish that should not be built immediately.
---

# Backlog management

The backlog lives in `backlog/BACKLOG.md` (versioned with the code, readable on GitHub, editable
by the PO directly). **The PO owns the order. You never reorder without being asked** — but you may
recommend a different order with reasoning.

## Structure of `backlog/BACKLOG.md`
Sections in priority order: **Now** (being built, max 1–2 items), **Next** (ranked, top = next),
**Later**, **Ideas** (not yet clarified), **Done** (most recent first, keep last ~20).

Each item is one line:
```
- [ ] B-012 · Invite team members by email · M · value: high · risk: security
```
- ID: `B-NNN`, incrementing, never reused.
- Size: S (hours), M (a day or two), L (several days — should usually be split), XL (must split).
- Tags (optional): `value:` high/medium/low, `risk:` guardrail concerns touched, `bug`, `tech-debt`.
- Optional detail file `backlog/items/B-012-invite-members.md` (from `_TEMPLATE.md`) for notes and
  context gathered before a spec exists. When work starts, a spec in `docs/specs/` replaces it.

## Operations
- **Add**: capture the wish in the PO's words, assign the next ID, estimate size, put it in
  **Ideas** (unclear) or at the bottom of **Next** (clear) unless the PO says where. Confirm back:
  "Added B-013 'Export to Excel' to Next, position 5."
- **Show**: present the Now and Next sections as a numbered list with size and value, plus counts
  for Later/Ideas. Plain language, no file dumps.
- **Reprioritise**: apply exactly what the PO says ("move B-013 to the top"). Then show the new top 5.
- **Recommend order** (only when asked or when it really matters): explain dependencies
  ("B-007 needs login from B-003 first"), risk ("payments before launch need the security review"),
  and value/effort. Give a recommendation with reasoning; let the PO decide.
- **Split**: for L/XL items, propose 2–4 smaller items that each deliver visible value.
- **Progress**: when building starts move the item to Now; when shipped, tick it, move it to Done
  with the date, and link the spec.
- **Found issues**: bugs, tech debt, or reviewer findings you notice during work go to Ideas or
  Next with a `bug`/`tech-debt` tag and a one-line reason. Tell the PO at the end of the task.

## Rules
- Never delete items; move dropped ones to Done with "(dropped: reason)".
- Keep the file human-friendly; the PO may edit it directly on GitHub. Respect their edits.
