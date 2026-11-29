---
name: design-audit
description: Audit every screen of the application against its design system (docs/design.md) and WCAG 2.2 AA - an automated crawl with Playwright and axe-core on phone and desktop, light and dark, plus the checks a tool can't make (keyboard, focus order, screen reader names, reflow, copy) - and write a ranked findings report under docs/audits/. Use when asked for a design, UI-consistency or accessibility audit, before launch or a release, as part of /audit, or to confirm a change keeps the level. Reports first; fixes only when asked.
---

# Design & accessibility audit

**It reports; it changes code only when the PO asks for fixes.**

## 1. Prepare
- Read `docs/design.md` and the catalogue page. Note the commit (`git log -1 --oneline`).
- Scope: every screen unless the PO names some; for a change, the screens in `git diff --stat`.
- Make sure seed/demo data exists so screens aren't empty (and also check the empty states).

## 2. Automated crawl (create it once, keep it in the repo)
If the project has no crawl yet, add `tests/e2e/audit-crawl` (Playwright test, tagged so it does
not run in the normal gate) that:
1. Signs in as each role (anonymous, user, admin…) using test accounts from the seed.
2. Follows every internal link from the start page (cap ~150 pages per role) plus a list of known
   routes that aren't linked.
3. On each page, at **390px phone** and **1280px desktop**, in **light and dark** if offered:
   - runs **axe-core** (`@axe-core/playwright`) with tags `wcag2a, wcag2aa, wcag21aa, wcag22aa,
     best-practice`;
   - checks for **horizontal scrolling** at phone width (reflow, 1.4.10);
   - checks **targets** smaller than 24×24 CSS px (2.5.8);
   - takes a screenshot.
4. Writes a JSON/Markdown summary (page, viewport, theme, violations).
Run it and collect the results.

## 3. Manual checks a tool can't make
- **Keyboard only**: every action reachable, visible focus, logical order, no traps, dialogs
  return focus.
- **Screen reader names**: buttons and links say what they do; form errors are announced.
- **Zoom 200% / text spacing**: nothing overlaps or is cut off.
- **Motion**: respects `prefers-reduced-motion`.
- **Consistency with the design system**: free colour/spacing values (`grep` for hex colours and
  px values in components), one-off components, overridden variants, missing states, inconsistent
  wording.

## 4. Report
`docs/audits/YYYY-MM-DD-design-audit.md`: verdict, then findings ranked **Blocker** (a user can't
complete a task, e.g. keyboard trap, unreadable contrast) → **High** → **Medium** → **Low**, each
with screen, viewport/theme, screenshot path, WCAG criterion or design rule, plain-language user
impact, and the fix. Add Blockers/High to the backlog (tag `risk: UX`) and ask the PO to confirm
priority.
