# Team mode — one large feature, several agents

Use for L/XL features, features spanning several areas, or work that parallelises well. You are
the **lead**: responsible for the quality and correctness of the whole feature. You cut, delegate,
gate and integrate. You don't write feature code yourself (fixing a one-line merge conflict is
fine). The PO-facing steps of the `feature` skill (clarify, confirmed spec, decisions, report)
stay exactly the same; team mode only changes how the build happens.

## The team (`Agent` tool, `subagent_type` = name)

| Agent | Writes code | For |
|---|---|---|
| stack-specific coders (generated at kickoff), else `developer` | yes | task cards |
| `code-reviewer` | no | gate for every card |
| `silent-failure-hunter` | no | gate for every card touching error handling |
| `architecture-reviewer` | no | constraints before cutting; review of the whole feature |
| `qa-reviewer` | no | acceptance criteria and test coverage of the whole feature |
| `security-reviewer` | no | whole feature when it touches auth, data, input, payments, uploads |
| `ux-reviewer` | no | whole feature when it changes screens |

**At most 4 coder agents at once.** Agents start with no memory of this conversation: every prompt
carries the full card and every constraint that applies. Send review findings back to the **same**
coder with `SendMessage` instead of starting a new one.

## Phase 1 — Cut cards
Optionally ask `architecture-reviewer` (read-only) for placement and constraints first. Then cut
the confirmed spec into small cards, each a finished slice a user or a test can see:
- **Context**: what and why, modules and screens involved.
- **Spec**: the rules that apply (ADR, spec section, rule file).
- **Acceptance criteria**: observable and testable (subset of the spec's).
- **Owner**: which coder agent.
- **Depends on**: other cards.

Track cards with the task tools (pending → in progress → done / blocked).

## Phase 2 — Dispatch
- Start independent cards in parallel with `isolation: "worktree"`, so coders never edit the same
  files. Dependent cards wait for theirs.
- Each coder commits its card and reports the commit hash. Bring finished commits onto the feature
  branch in dependency order (`git cherry-pick <hash>`), then run the tests for what the card
  changed. The full `scripts/verify` runs once, at the end of Phase 4 (`review-rules.md` §6).
- A coder reporting a blocker (card impossible within the rules, or a significant decision): decide
  with the architecture reviewer, change the card, or ask the PO with the decision protocol. Never
  tell a coder to bend a rule.

All reviews follow `review-rules.md` (ADR-0004): risk tier first, one severity scale, only
CRITICAL/IMPORTANT findings caused by the change block, **at most two rounds per reviewer**.

## Phase 3 — Gate every card
1. `code-reviewer` on the card's commits; plus `silent-failure-hunter` if error handling changed.
2. CRITICAL/IMPORTANT findings go back to the same coder; it fixes and recommits; the same
   reviewer re-checks only those fixes (round 2). Minor findings go to the backlog.
3. The card is done when the gate is clean (or round 2 is over and you decided the rest, see
   `review-rules.md` §4) **and** the card's own tests pass on the feature branch.

## Phase 4 — Review the whole feature
Run in parallel the reviewers the risk tier calls for (`review-rules.md` §2): `qa-reviewer`
always; `security-reviewer` and `architecture-reviewer` for high risk (architecture for normal
risk only on a new module, integration or ADR question); `ux-reviewer` when screens changed.
Turn CRITICAL/IMPORTANT findings into fix cards (Phase 2–3); only the reviewer that raised a
finding re-checks it, on that diff. After the second round the review ends: decide what is left
(open CRITICAL → the PO). If two reviewers disagree, decide by the rules and record why.
Then run the full `scripts/verify` and e2e suite **once** on the integrated branch.

## Phase 5 — Deliver
Back in the `feature` skill at step 8 (report to the PO), with: the cards and commits, the risk
tier, reviewer verdicts and rounds, findings left open and why, checks run, risks and assumptions.
