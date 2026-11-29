---
name: ux-design
description: UX and visual design standards — user flows, information hierarchy, design system and tokens, all interaction states, responsive layout, accessibility (WCAG 2.2 AA), microcopy, forms and feedback. Use when designing or building any user interface, screen, form, email or mobile view.
---

# UX & design

## Process
1. Start from the user's goal in the spec. Sketch the flow (screens and transitions) in text or a
   simple diagram and confirm it with the PO for anything non-trivial.
2. Reuse the design system (tokens + components). Add new components only when needed.
3. Build every state: **empty, loading, success, error, partial, disabled, no-permission**.
4. Verify in the browser at mobile (≈375px), tablet and desktop widths; show the PO screenshots
   for visible changes.

## Design system
- Tokens for colour, spacing, typography, radius, shadows defined once (CSS variables / Tailwind
  theme). No hard-coded colours or magic spacing values in components.
- Clear hierarchy: one primary action per screen; consistent placement of actions.
- Typography: max ~75 characters per line, base font ≥ 16px, sufficient line height.
- Ask the PO early for brand inputs (logo, colours, tone of voice); otherwise propose 2 options.

## Accessibility (WCAG 2.2 AA — mandatory)
- Colour contrast ≥ 4.5:1 text, ≥ 3:1 large text/UI elements; never rely on colour alone.
- Full keyboard operation, visible focus, logical tab order, no keyboard traps.
- Semantic HTML first (button, link, label, headings in order); ARIA only when needed.
- Every input has a visible label; errors are announced and explain how to fix.
- Touch targets ≥ 24×24 CSS px (aim 44×44 on mobile); respect `prefers-reduced-motion`.
- Images have meaningful alt text (or empty alt if decorative).
- Automated axe checks in e2e tests + a manual keyboard walk-through for new screens.

## Forms & feedback
- Validate inline after the user leaves a field; keep entered data on error.
- Buttons say what they do ("Send invitation", not "Submit"). Confirm destructive actions and
  offer undo where possible.
- Every action gives feedback within ~100ms (pressed state, spinner, optimistic update).

## Microcopy
Plain, friendly, specific. Errors: what happened + how to fix ("This email is already on your
team"). No blame, no codes shown to users. Use the PO's domain vocabulary consistently.

## Performance as UX
Target Core Web Vitals "good" (LCP < 2.5s, INP < 200ms, CLS < 0.1). Optimise images, lazy-load
below the fold, avoid layout shift.

## Internationalisation
If more than one UI language is planned (brief), externalise all strings from the start and
format dates, numbers and currencies by locale.
