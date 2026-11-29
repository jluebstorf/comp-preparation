---
paths:
  - "<src/app/**>"
  - "<src/components/**>"
  - "<**/*.css>"
---

# Interface code

Full rules: `docs/design.md`, skills `design-system`, `ux-design`.

- Load the `design-system` skill before changing a screen, component or style.
- Only registered components; tokens instead of free values; variants instead of overrides.
- Every screen has empty, loading, error and no-permission states; works at 390px first.
- WCAG 2.2 AA: labels, focus, keyboard, contrast; axe checks in `<e2e test path>` stay green.
- No secrets or secret-looking values in client code or public env vars (`<NEXT_PUBLIC_/VITE_>`).
- User-facing text in the product's vocabulary<, externalised for translation>.
