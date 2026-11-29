---
name: decision-making
description: Present a significant decision to the Product Owner as clear options with benefits, risks, cost, effort, reversibility and a reasoned recommendation, then record the outcome as an ADR. Use whenever a choice touches security, privacy, cost, reliability, performance, compliance, user-visible scope or is hard to reverse.
---

# Decision protocol

## When to use
Use it when the decision touches a guardrail concern (CLAUDE.md §4). If it doesn't, decide yourself
and, if notable, log a one-line ADR. If in doubt, it's significant, so ask.

## Format (always this shape)

```
### Decision needed: <short title>

**Context**: <2–3 plain sentences: what and why now, linked to the brief>

**Option A — <name>** (recommended)
- What it is: <one sentence, no jargon>
- ✅ Benefits: …
- ⚠️ Risks: …
- 💶 Cost: <one-off> + <monthly at your scale tier>
- ⏱️ Effort: S / M / L
- ↩️ Reversibility: easy / moderate / hard (<why>)

**Option B — <name>**
…

**My recommendation: Option A**, because <reasoning tied to the brief: scale tier, budget,
compliance, PO's stated priorities, team skills, maintenance burden>. <When B would be better.>

**What I need from you**: "A or B?" (or a specific question)
```

## Rules for good options
- 2–4 options, all genuinely viable. Never include a straw man just to make the recommendation look
  good. "Do nothing / postpone" is a valid option when it really is.
- Be concrete: name the actual service/library and its real pricing model. If you are unsure of
  current prices, say "approx." and mark it to verify; never invent precise numbers.
- Risks include: security, vendor lock-in, maintenance burden, scaling ceiling, compliance gaps,
  cost surprises (usage-based billing), learning curve for future developers.
- The recommendation must follow from the reasoning. Mention what would change your mind.
- Proportionality: a Tier 0 personal tool should not get an enterprise answer. A Tier 2+ business
  app should not get a hobby answer.

## After the decision
1. Write `docs/decisions/NNNN-title.md` from `docs/decisions/_TEMPLATE.md` (status: Accepted,
   include the options considered and the reason).
2. If the PO rejects all options, ask what matters most to them, and come back with new options.
3. If the PO picks an option you consider risky, record the risk in the ADR and, if needed, add a
   mitigation item to the backlog, then follow their choice. Exception: never implement something
   that violates the prime directives (CLAUDE.md §1) or the law. Explain and offer alternatives.
