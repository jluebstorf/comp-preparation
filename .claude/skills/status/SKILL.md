---
name: status
description: Give the Product Owner a plain-language status report of the project — what shipped, what is in progress, what is next in the backlog, open risks, decisions waiting on them, health of the quality gate, and running cost. Use when the user says /status, "where are we", "what's the state", or returns after a break.
---

# Status report

Gather facts (do not guess):
1. `backlog/BACKLOG.md` — Now, top 5 of Next, recently Done.
2. `CHANGELOG.md` — last entries.
3. `git log --oneline -15` and `git status` — uncommitted or unpushed work.
4. Run `scripts/verify` — pass/fail (summarise failures in plain words).
5. `docs/decisions/` — any ADR with status "Proposed" (waiting for the PO).
6. `docs/product/brief.md` — scale tier and budget, to compare against current cost estimate.

Report format (short, no jargon):
```
📍 Project: <name> — <one-line purpose>
✅ Recently shipped: …
🔨 In progress: …
⏭️ Next up (your priority order): 1. … 2. … 3. …
⚠️ Needs your decision: … (or "nothing")
🩺 Health: quality checks passing / failing (why) · last audit: <date or never>
💶 Estimated running cost: … per month (budget: …)
🧯 Risks: …
```
End with one suggested next action and ask whether to proceed.
If the last `/audit` is older than ~30 days or never ran and the app is live, recommend one.
