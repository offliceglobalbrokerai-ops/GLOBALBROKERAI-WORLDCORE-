# WORLD COMMERCE & LICENSE — EXTERNAL ACCEPTANCE PLAN

Status: scenarios specified; all are pending execution.
Target branch: `worldcore-development`.
No tests, builds, browser checks, security scans or GitHub Actions are run as part of this documentation change.

## A. Existing sales foundation — verify before extension

- [ ] Product SKU is unique within tenant; cross-tenant access is denied.
- [ ] Product status changes require the current version.
- [ ] Quote lines snapshot SKU, description, quantity, unit price, currency and tax amount.
- [ ] Mixed currencies, booleans, floats, negative and overflow monetary values are rejected.
- [ ] Quote cannot be sent without required tax-review evidence.
- [ ] Only accepted quote converts to an order.
- [ ] Repeated conversion cannot create a duplicate order.
- [ ] Invalid state transitions and stale versions fail safely.
- [ ] Sales audit is tenant-scoped and append-only.

## B. Global commerce — new implementation tests

- [ ] Offering visibility obeys country, jurisdiction and customer-segment rules.
- [ ] Price-book approval requires sales, tax and payment evidence.
- [ ] Price effective dates and end dates are evaluated in UTC.
- [ ] Checkout intent is bound to authenticated customer, immutable order and price snapshot.
- [ ] Duplicate idempotency key returns the original intent and cannot create a second charge.
- [ ] Invalid, unsigned, stale and replayed payment webhooks are rejected.
- [ ] Provider timeout is reconciled before retry; uncertain payment is never blindly charged again.
- [ ] Payment success, refund, chargeback and settlement are distinct states.
- [ ] Invoice creation is idempotent and linked to verified order/payment references.
- [ ] Subscription renewals, grace periods, cancellation and proration follow explicit policies.
- [ ] Refund and chargeback revoke or adjust entitlements according to reviewed rules.
- [ ] Free Core remains available when billing provider or network is unavailable.
- [ ] Partner commission excludes refunded, reversed and unsettled amounts.
- [ ] Customer portal enforces tenant and account boundaries.
- [ ] Analytics distinguish booked, invoiced, collected and recognized revenue.

## C. Rights registry — new implementation tests

- [ ] Rights record cannot become active without immutable evidence references.
- [ ] Evidence hash, reviewer and review date are mandatory for verified status.
- [ ] Unauthorized actor cannot approve or revoke rights.
- [ ] Submitter cannot self-approve when separation of duties is enabled.
- [ ] Expired, revoked, suspended or disputed rights cannot authorize new distribution.
- [ ] Territory, purpose, channel, seat, device and usage limits are enforced.
- [ ] Customer licence references the exact terms version and source rights record.
- [ ] Renewal creates a new term and preserves prior licence history.
- [ ] Revocation is auditable and propagates to linked customer entitlements.
- [ ] Tenant A cannot read or alter Tenant B rights records.
- [ ] Licence metadata cannot contain secrets or raw payment credentials.
- [ ] Open-source notices and SBOM are generated and checked for each release.
- [ ] Third-party AI model, dataset, plugin and API terms are recorded separately.
- [ ] Missing evidence fails closed; public URL or file possession is not accepted as proof.

## D. End-to-end scenarios

- [ ] Customer discovers an eligible offer, sees local currency and terms, and submits an enquiry.
- [ ] Approved offer becomes a quote with immutable price and licence terms.
- [ ] Accepted quote creates one order and one checkout intent.
- [ ] Verified payment creates the customer licence and feature entitlement exactly once.
- [ ] Customer can retrieve the licence terms, invoice and entitlement status.
- [ ] Cancellation, failed renewal, refund, chargeback and licence expiry each produce correct audited outcomes.
- [ ] Reseller can sell only products, territories and rights explicitly granted to that reseller.
- [ ] Provider outage does not create duplicate charges or falsely activate licences.

## E. Independent review before production

- [ ] Payment provider sandbox and production credentials reviewed separately.
- [ ] Country-specific tax, consumer, privacy, digital-content and subscription rules reviewed by qualified professionals.
- [ ] IP ownership, open-source obligations, model/data terms and sublicensing rights reviewed.
- [ ] Threat model, penetration test, webhook replay test and tenant-isolation review passed.
- [ ] Accessibility, localization, currency rounding and support/refund operations accepted.
- [ ] Backups, restore, reconciliation and incident-response procedures exercised.

## Current known boundaries

The existing commerce code has catalogue, regional price, enquiry and business quote/order foundations, but this does not establish a production checkout, payment processing, subscription billing or customer software-licence service. The existing entitlements catalogue is not a customer licence registry. The repository's MIT root licence must be reconciled with any proposed proprietary/commercial licensing strategy before claims are made.
