---
name: design-system
description: Create and protect the application's design system - docs/design.md (principles, tokens, components, patterns), the token and component source in code, and a living component page - and follow its rules while building any screen - only registered components, tokens instead of free values, variants instead of overrides, all states, both themes if offered, phones first, WCAG 2.2 AA. Includes the intake steps when a needed component doesn't exist yet and a review mode to question the system itself. Use when setting up UI during /kickoff, whenever writing or reviewing templates, components, CSS or front-end code, for "quick visual fixes" like "make this button red", and when asked to review or improve the design system.
---

# Design system

The design system is how the app stays consistent, accessible and cheap to change. It has three
parts, created during `/kickoff` for any app with a user interface:

| Part | Where | Role |
|---|---|---|
| Specification | `docs/design.md` | principles, tokens, components, patterns, rules; the source of truth |
| Implementation | token file (CSS variables / Tailwind theme / native theme) + component folder | the component library |
| Living catalogue | a `/design` page (web, dev-only or admin) or a component story file | every component in every state, light and dark |

## Setting it up (kickoff)
1. Ask the PO for brand inputs (logo, colours, fonts, tone, apps they like). If none, propose two
   directions with the decision protocol.
2. Write `docs/design.md`: character (3–5 adjectives), tokens (colour roles not raw colours:
   `--color-surface`, `--color-text-muted`, `--color-danger`; spacing scale; type scale; radii;
   shadows; motion), components with their variants and states, layout and navigation patterns,
   copy rules, accessibility level.
3. Implement tokens once; build the base components (button, link, input, select, checkbox,
   form field with label and error, card/tile, table/list, badge, alert/toast, dialog, empty state,
   loading state, navigation) on an accessible foundation.
4. Build the catalogue page and add it to the e2e/accessibility tests.

## Rules while building (gatekeeper mode)
- **Only registered components.** No one-off markup for something the system has.
- **Tokens, never free values**: no raw hex colours, pixel spacing or font sizes in components.
- **Variants, not overrides**: "make this button red" means using/adding a `danger` variant in the
  system, not a local style. Explain this to the PO in one sentence when it comes up.
- **Every state** for every screen: empty, loading, success, error, partial, disabled,
  no-permission.
- **Phones first**, then tablet and desktop. Both themes if the app offers dark mode.
- **Accessibility**: WCAG 2.2 AA minimum (contrast, keyboard, focus, labels, targets, motion).
- Copy in the product's vocabulary (brief and specs).

## When a component is missing (intake)
1. Check the catalogue and `docs/design.md`: is there a variant that fits?
2. If not, design the component in the system first: purpose, variants, states, tokens, accessible
   behaviour (keyboard, ARIA, focus), copy. Add it to `docs/design.md` and the catalogue.
3. Only then use it on the screen. If it changes the look of existing screens or adds a new
   pattern users will notice, it is a significant UX decision: ask the PO.

## Review mode: is the system itself right?
When asked to review or improve the system (or before a large redesign): find rules that
contradict each other, tokens that don't earn their place, missing patterns, components that make
screens harder to use. Propose changes with options and a recommendation (decision protocol);
change nothing until the PO picks.
