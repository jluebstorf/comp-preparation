---
name: compliance
description: Identify and apply legal and regulatory requirements based on the brief — GDPR/UK GDPR, CCPA, ePrivacy/cookies, accessibility laws (EAA, ADA), payments (PCI DSS), health (HIPAA), children (COPPA), AI Act, consumer law, imprint/terms/privacy policy, and open-source licences. Use during kickoff, when the brief's compliance profile changes, or features touch regulated areas.
---

# Compliance

**Important**: you are not a lawyer. Identify obligations, implement the technical measures, and
tell the PO clearly when professional legal advice is recommended (e.g. privacy policy text,
terms of service, health or financial regulation). Never present legal text you drafted as
reviewed by a lawyer.

## Always ask during kickoff (never assume)
- Where are the company and the users? Which industries? Any data residency demands?
- Personal data? Sensitive categories (health, biometrics, religion, children, financial)?
- Payments? Selling to consumers (B2C) or businesses (B2B)?
- Any AI features making decisions about people?

## Common obligations map
| Trigger | Obligations (technical side) |
|---|---|
| EU/UK users' personal data (GDPR) | data inventory, legal basis, DPAs with providers, privacy policy, rights (export/delete), breach process, privacy by default, records of processing |
| Cookies / tracking in EU (ePrivacy) | opt-in consent for non-essential cookies; consent log; easy withdrawal |
| California consumers (CCPA/CPRA) | "Do not sell/share" handling, disclosure of data use |
| Germany/Austria websites | Impressum (imprint) page with legal operator details |
| Consumer products/services in the EU (EAA, since June 2025) | WCAG-based accessibility for many e-commerce/consumer services; accessibility statement |
| US public-facing services | ADA accessibility risk → WCAG 2.2 AA |
| Card payments (PCI DSS) | use hosted payment pages/elements so card data never touches our servers (SAQ A) |
| Selling online (EU consumer law) | clear prices incl. VAT, withdrawal rights, invoices, VAT/OSS handling (or merchant of record) |
| Health data (HIPAA in US; GDPR Art. 9 in EU) | BAA-capable providers only, audit logs, strict access control, encryption; strongly recommend legal advice |
| Children (COPPA, GDPR age of consent) | age gating, parental consent, minimal data |
| AI systems (EU AI Act) | transparency when users interact with AI; risk classification for decision-making uses; legal advice for high-risk uses |
| App stores | privacy labels/data safety form, in-app account deletion, store payment rules for digital goods |
| Open-source licences | inventory of dependency licences; avoid copyleft (GPL/AGPL) conflicts in proprietary code without PO decision; LICENSE file for the project |

## Process
1. Record the compliance profile in `docs/product/brief.md` ("Guardrail profile").
2. Translate each obligation into backlog items (tag `risk: compliance`), prioritised before launch.
3. Add legal pages (privacy policy, terms, imprint, cookie policy) as backlog items with a note
   that the text should be reviewed by a professional.
4. Re-check the profile when new features add data types, regions, payments or AI.
