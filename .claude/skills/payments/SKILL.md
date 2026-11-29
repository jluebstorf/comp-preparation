---
name: payments
description: Implement payments and subscriptions safely — provider choice (Stripe vs merchant of record), hosted checkout, webhooks as source of truth, idempotency, entitlements, taxes, invoices, refunds, dunning, test mode and PCI scope. Use when an app takes money in any form.
---

# Payments

## Provider decision (present via decision protocol)
- **Stripe** (or Adyen/Mollie for EU-local methods): most flexible; you are the merchant, so you
  handle VAT/sales tax registration and filing (Stripe Tax helps compute, not file).
- **Merchant of record** (Paddle, Lemon Squeezy, etc.): they sell on your behalf and handle global
  tax and invoicing; higher fees; less control. Often best for solo founders selling digital
  products worldwide.
- **App stores**: digital goods inside iOS/Android apps generally must use in-app purchase
  (check current store rules and regional exceptions); RevenueCat simplifies this.

## Implementation rules
1. **Never handle raw card data.** Use hosted Checkout / Payment Elements → PCI SAQ A scope.
2. **Webhooks are the source of truth** for payment and subscription state. Verify signatures,
   store processed event IDs (idempotency), tolerate out-of-order and duplicate events.
3. **Entitlements** (what a user may access) derive from stored subscription state, checked on
   the server — never from client-side flags or success-page redirects.
4. Use idempotency keys for create-payment calls; never double-charge on retries.
5. Prices/products defined in the provider dashboard or config, referenced by ID; amounts in
   minor units.
6. Handle: failed payments and dunning (retry emails), cancellations (end of period vs.
   immediate), upgrades/downgrades with proration, refunds, disputes, trials, coupons.
7. Customer self-service via the provider's customer portal where possible.
8. Invoices/receipts compliant with the PO's jurisdiction (company details, VAT IDs).
9. **Test mode only** in development and CI; separate keys per environment; live keys only in
   the production secret store.
10. e2e test the full flow in test mode (checkout → webhook → entitlement → cancel).

## Ask the PO
Pricing model (one-off, subscription tiers, usage-based, seats), currencies, countries, trial,
refund policy, B2B invoicing needs (VAT ID, purchase orders).
