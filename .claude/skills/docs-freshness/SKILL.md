---
name: docs-freshness
description: Find documentation that is obsolete, superseded or out of step with the code - README, docs/**, specs, ADRs, backlog, CHANGELOG, .env.example, .claude/skills and rules - and report what to update, archive or delete. Use when asked for stale or outdated docs, to tidy up, before a release or an audit, or every few weeks on a live project. Read-only by default.
---

# Docs freshness check

Code is the source of truth: when a doc and the code disagree, the doc is the suspect, unless the
doc is a spec or backlog item describing work not done yet.

## Ground rules
- **Report first.** Change files only after the Product Owner says which findings to act on.
  Never delete an ADR: supersede it with a new one. Never delete a backlog item: move it to Done
  with "(dropped: reason)".
- Every finding names the file and line, the claim, the evidence in the code or git history
  (path, command output, commit), and a proposed action.
- Separate **obsolete** (describes something that no longer exists or was decided otherwise) from
  **behind** (right in spirit, but names, numbers, paths or commands drifted) from **unfinished**
  (planned work, which is fine). Only the first two are findings.

## What to check
1. Inventory: `git ls-files '*.md'` and, per file, `git log -1 --format='%h %cs %s' -- <file>`.
2. **README**: every command still works (run the safe ones), prerequisites and versions match.
3. **`.env.example`**: every variable the code reads is listed, none that it no longer reads.
4. **Specs**: status matches reality (built/shipped); acceptance criteria match the behaviour.
5. **ADRs**: accepted decisions still describe the code; contradictions become a proposed new ADR.
6. **Backlog**: items marked Now that are done; Done items without a CHANGELOG entry.
7. **CHANGELOG**: shipped changes missing; unreleased section stale.
8. **Data inventory** (`docs/product/data-inventory.md`): matches the stored personal data.
9. **Agent setup**: `CLAUDE.md`, `.claude/rules/` and skills point to files, commands and paths
   that exist; rule files agree with the documents they summarise.
10. **Runbook** (`docs/operations/`): deploy, rollback and restore steps match the pipeline.

## Report
Findings grouped by file, ranked by how much a stale doc could mislead (wrong commands and wrong
security/privacy statements first). End with the proposed actions as a numbered list the Product
Owner can approve by number.
