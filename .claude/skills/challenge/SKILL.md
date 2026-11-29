---
name: challenge
description: Challenge an idea hard before anything is built - is it already solved, does it fit the brief, the specs and the decisions, what can go wrong, what are the alternatives, and what would you recommend. Use when the Product Owner says /challenge, "poke holes in this", "is this a good idea?", "what am I missing?", or before committing to a large or risky feature.
---

# Challenge an idea

**Idea:** "$ARGUMENTS"

Challenge it hard and constructively. The goal is a better decision for the Product Owner, not a
verdict. Plain language; explain any technical point in one sentence.

## Look before you argue
- **The code**: is this already solved, partly or under another name? Name the screen or module.
- **The brief** (`docs/product/brief.md`): does it serve the goals, users, scale tier, budget and
  the "worst outcome" the product must avoid?
- **The backlog and specs**: does it duplicate, contradict or depend on another item?
- **The decisions** (`docs/decisions/`): does it strain an ADR?

## Then answer, in this order
1. **Already there?** What exists and how far it goes.
2. **Fit**: with the brief, the specs, the architecture and the design system. Name what it strains.
3. **What can go wrong**: for users, data and privacy, security, cost, reliability, performance,
   legal, maintenance. Concrete scenarios, not categories.
4. **Alternatives**: at least two, including the smallest change that would do, each with what it
   costs and what it gives.
5. **Benefits and drawbacks** of the idea as proposed.
6. **Effort and reach**: what it touches, size (S/M/L/XL), whether it needs an ADR.
7. **Recommendation**: what you would do and why, and what would change your mind.

Collaborative tone, no hedging. End with: "Want me to add this to the backlog / write a spec?"
