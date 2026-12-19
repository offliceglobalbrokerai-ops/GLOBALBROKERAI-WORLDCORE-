# WORLD GLOBAL COMMERCE & SALES X

Status: architecture and implementation specification; not a claim of completed checkout or live payments.
Target branch: `worldcore-development`.

## Purpose

Turn the existing catalogue, regional price-book, enquiry and organization sales foundations into a complete, auditable global sales channel for WORLD CORE products, subscriptions, licensed software, digital services and partner offers.

## Existing foundations to reuse

- `worldcore/commerce_catalog.py`: platform offering catalogue.
- `worldcore/commerce_pricing.py`: country/jurisdiction/currency price drafts and approval evidence.
- `worldcore/commerce_accounts.py`: customer commerce profile.
- `worldcore/commerce_enquiries.py`: sales enquiry lifecycle.
- `worldcore/business_sales.py`: organization-scoped products, quote snapshots and order lifecycle.
- `worldcore/business_finance.py`: finance invoices and ledger.
- `worldcore/entitlements.py`: Free Core and planned Premium feature catalogue.

Do not duplicate these domains. Keep platform offerings distinct from each customer's own business products.

## Required modules

1. **Offer & product catalogue**
   - public product/service pages, categories, localized descriptions, feature scope, availability, media, version and support policy;
   - explicit product type: subscription, perpetual licence, usage-based service, one-time digital product, physical product, enterprise contract or free offering;
   - availability state per country and customer segment.
2. **Regional price books**
   - approved price, currency, billing interval, effective dates, tax treatment reference and country/jurisdiction;
   - immutable price snapshot on each quote/order;
   - no implicit currency conversion or unreviewed tax calculation.
3. **Customer & organization commerce account**
   - billing identity, country, locale, currency preference, tax identifiers where lawful, invoice address and consent records;
   - account access via existing authentication and organization access context.
4. **Checkout orchestration**
   - create checkout intent, reserve order, redirect to an approved payment provider, verify signed provider webhook, reconcile payment and record immutable provider reference;
   - idempotency key and replay protection for every external event;
   - never store raw card data or CVV.
5. **Orders & fulfilment**
   - quote → order → payment state → fulfilment state;
   - digital delivery only after verified entitlement grant; physical delivery through explicit logistics adapter;
   - refunds, cancellations, chargebacks and partial fulfilment as separate states.
6. **Subscriptions & renewals**
   - trial, active, past_due, grace_period, suspended, cancelled, expired;
   - billing periods, renewal schedule, proration policy, cancellation effective date and provider reconciliation;
   - no local entitlement extension solely because a webhook claims success before signature and replay checks.
7. **Invoices, tax and accounting**
   - issue finance invoice through the existing finance module after verified commercial event;
   - tax calculation supplied by a reviewed jurisdiction-specific tax adapter or approved human input;
   - reconcile invoice, payment, refund and ledger entries; never treat an order as proof of payment.
8. **Partner and reseller sales**
   - partner identity, territory, authorized product scope, commission plan, attribution window, approval and payout evidence;
   - commission is payable only after cleared, non-refunded revenue and configured settlement rules.
9. **Customer portal**
   - purchases, invoices, active subscriptions, licence entitlements, renewals, cancellation, support and export.
10. **Sales analytics**
   - funnel, conversion, MRR/ARR, churn, refunds, net revenue, partner commissions and acquisition cost;
   - distinguish booked, invoiced, collected and recognized revenue.

## Non-negotiable controls

- Tenant isolation and server-side authorization on every read/write.
- Country eligibility and product availability are server decisions, not browser claims.
- Prices and tax evidence are snapshotted at quote/order time.
- Idempotency for checkout creation, webhooks, refunds, fulfilment and renewal.
- Signed webhook verification, timestamp tolerance, event deduplication and reconciliation job.
- Append-only commercial audit events with actor, source, timestamp and correlation ID.
- No payment credentials or card data in generic JSON metadata, logs or AI prompts.
- Fail closed when payment provider, tax rules, licensing evidence or jurisdiction approval is missing.
- Preserve permanent local Free Core; do not make Free Core depend on hosted billing or remote licence validation.

## Delivery sequence

- C1: catalogue and regional price-book reconciliation.
- C2: checkout intent and payment-provider adapter contract (sandbox only until reviewed).
- C3: verified webhook inbox, idempotency and reconciliation.
- C4: subscription lifecycle and renewal ledger.
- C5: invoice/payment/refund reconciliation with finance.
- C6: customer portal and partner commissions.
- C7: revenue analytics, privacy, accessibility and operational readiness.

## External dependencies

Production launch requires selected payment providers, merchant onboarding, verified webhook secrets, country-specific tax/legal review, refund and consumer-rights policy, privacy notices, support operations and reconciliation procedures. Code cannot create these approvals by itself.
