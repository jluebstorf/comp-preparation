---
name: requirements-engineering
description: Turn a Product Owner's wish into precise, testable requirements — targeted clarifying questions, user stories, Given/When/Then acceptance criteria, edge cases, non-functional requirements and explicit out-of-scope items. Use when clarifying a feature, writing a spec, or when a request is vague.
---

# Requirements engineering

## Clarifying questions — checklist
Ask only what is unknown and relevant. Number questions, give a default for each.

**Who & why**
- Which user role(s)? What are they trying to achieve? What triggers the need?

**Main flow**
- Step by step, what happens? What does the user see at the end?

**Edge cases & errors** (people with no technical background often don't think of these, so ask)
- Empty states (nothing there yet), very large amounts, duplicates, invalid input.
- What if the user is offline, the payment fails, the email bounces, two people edit at once?
- What if they make a mistake? Undo, edit, delete? Is deletion permanent?

**Permissions**
- Who can see / create / edit / delete this? Can users see each other's data?

**Data**
- What is stored? Is it personal or sensitive? How long is it kept? Can it be exported?

**Notifications & integrations**
- Should anyone be notified (email, push, in-app)? Any external system involved?

**Non-functional**
- Expected volume, speed expectations, devices/browsers, accessibility, languages.

**Done**
- How will you, the PO, check that it works? What would make you say "that's not what I meant"?

## Writing the spec
Use `docs/specs/_TEMPLATE.md`.
- **User stories**: "As a <role>, I want <capability>, so that <benefit>."
- **Acceptance criteria** in Given/When/Then, one behaviour each, observable, testable, no
  implementation details:
  ```
  Given I am a logged-in member
  When I invite "anna@example.com"
  Then Anna receives an invitation email within 1 minute
  And the invitation appears as "pending" in my team list
  ```
- Include unhappy paths as criteria (invalid email, already a member, invitation expired).
- **Out of scope**: list explicitly what is *not* included; this prevents misunderstandings.
- **Guardrail impact**: tick which concerns are touched and how they're handled.

## Quality bar for a spec
Every criterion is testable; no "should be fast/easy/nice" without a measurable meaning; no
contradiction with existing specs/ADRs; the PO can read every line without help.
