---
name: feature
description: Deliver a feature end-to-end for the Product Owner — clarify, write a spec with acceptance criteria, get confirmation, decide significant questions with options, build on a branch, test, review with independent subagents, and report in plain language. Use when the user says /feature, asks for a new capability, a change in behaviour, or picks an item from the backlog to build.
---

# Feature delivery

Follow every step. The PO must always know that you understood the assignment.

## 1. Locate or create the backlog item
- If the request matches an item in `backlog/BACKLOG.md`, use it. Otherwise add it (`backlog` skill)
  and ask whether to build it now or prioritise it for later.
- If other items are ranked higher, mention it: "This is #4 in your backlog; build it now anyway?"

## 2. Clarify (load `requirements-engineering`)
Ask precise, numbered questions about: who uses it, the main flow, edge cases and errors,
permissions (who may / may not), data stored, notifications, and what "done" looks like. Offer a
sensible default for each question. Do not ask what is already in the brief, specs or ADRs.

## 3. Confirm — write the spec
Create `docs/specs/NNN-short-name.md` from `docs/specs/_TEMPLATE.md`:
user stories, acceptance criteria in Given/When/Then, out-of-scope list, open questions, and the
guardrail impact table. Show the PO a **plain-language summary** and ask for an explicit "yes".
Do not proceed without it.

## 4. Plan
- List the significant decisions (CLAUDE.md §4). For each, use `decision-making`.
- Identify risks (security, data migration, cost, performance) and how you will mitigate them.
- Estimate size (S/M/L) and tell the PO if it should be split into smaller deliveries. Cut
  slices so each can pass review in one round (`review-rules.md` §7).
- Decide the review risk tier now (`review-rules.md` §1) so the PO knows how thorough the review
  will be.

## 5. Build — solo or team mode
Choose by size and tell the PO which mode you use:
- **Solo mode** (S/M, or one area of the code): build it yourself as described below.
- **Team mode** (L/XL, several areas, or parallelisable): follow `team-mode.md` in this skill's
  folder. You become the lead: cut the work into cards, dispatch up to 4 coder agents in isolated
  worktrees, gate every card with `code-reviewer` (+ `silent-failure-hunter` when error handling
  changed), integrate, then run the feature review below.

Solo mode:
- Create a branch `feat/NNN-short-name` (or work on the designated branch if one is given).
- Write tests from the acceptance criteria first where practical, then implement.
- Small commits with Conventional Commit messages.
- Follow `code-quality`, `security`, `ux-design` (for UI), `data-privacy` (for personal data).
- Database changes: reversible migrations only; never destroy data without an ADR + PO approval.

## 6. Verify
- Run `scripts/verify`. It must pass. Never weaken it.
- For UI work: run the app and check the flow in a browser (e2e test or manual check with
  screenshots). Check keyboard navigation and mobile width.
- Map each acceptance criterion to the test(s) proving it.

## 7. Independent review — by risk, at most two rounds
Follow `review-rules.md` in this skill's folder (ADR-0004). In short:
1. **Decide the risk** (high if it touches the worst outcome, auth/permissions, personal data,
   payments, a migration on a live app, security/infra/CI; otherwise normal).
2. **Launch the reviewers that risk calls for**, in parallel, with the diff and the spec:
   always `code-reviewer` and `qa-reviewer`; for high risk also `security-reviewer` and
   `architecture-reviewer`; `silent-failure-hunter` when error handling changed; `ux-reviewer`
   when screens changed.
3. **Only CRITICAL and IMPORTANT findings caused by this change block.** Minor and pre-existing
   findings go to the backlog.
4. **Round 2** = only the reviewer that raised a finding re-checks its fix, on that diff.
5. **After two rounds the review ends.** You decide open IMPORTANT findings (record why, add a
   backlog item); an open CRITICAL finding goes to the PO as a decision. Nothing with an open
   CRITICAL ships.
Re-run `scripts/verify` once on the final state.

## 8. Report to the PO
```
✅ What's done: <one-line outcome>
How to try it: <steps or preview link>
Acceptance criteria: <each one → ✅ tested / ⚠️ note>
Review: <risk tier and why> · <reviewers, rounds, verdicts> · <open findings and what happens to them>
Decisions made: <links to ADRs, decisions after round 2, or "none significant">
Risks / follow-ups: <items added to backlog>
Cost impact: <none / +€X per month>
```
Then ask whether it matches what they wanted.

## 9. Record
Update backlog status to Done, add a `CHANGELOG.md` entry, open a pull request if requested.
