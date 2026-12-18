# Commercial catalogue — current status

## Purpose

The commercial catalogue is the provider-neutral source of product identifiers and
their release status. It is not a payment processor, subscription manager, invoice
engine or proof that a feature is production-ready.

## Current catalogue

| Offering | Intended customer | Commercial model | Status |
|---|---|---|---|
| WORLD CORE X Free Core | Individuals, businesses, developers | Free | Available |
| PICO Intelligence | Individuals, businesses, enterprises | Subscription | Planned |
| Business Workspace | Small businesses, mid-market, enterprises | Subscription | Planned |
| AI Orchestration | Developers, businesses, platforms | Usage | Planned |
| Global API and Integrations | Developers, platforms, enterprises | Usage | Planned |
| Plugin Marketplace | Developers, businesses, platforms | Transaction | Planned |
| Global Trade Intelligence | Manufacturers, traders, logistics, enterprises | Subscription | Planned |
| Enterprise Governance | Large enterprises, institutions | Contract | Planned |

The exact scope, regional availability, limits, support commitments and prices for
planned offerings must be approved before any sales flow is enabled. No price is
hard-coded into feature authorization.

## Sale safety

The module worldcore/commerce_catalog.py is the authoritative catalogue for this milestone.
Only entries marked available pass require_sellable. Planned, beta and retired
entries are rejected. This prevents a future checkout implementation from selling
a roadmap item by mistake.

## Free Core guarantee

The Free Core is permanently free and does not require billing, remote licence
validation or a payment provider. Premium cancellation must never disable Free Core
or lock local customer data.

## Not implemented yet

- Customer billing profiles and payment provider integration.
- Quotes, checkout, orders, subscriptions, invoices, credits and refunds.
- Usage metering, quotas and payment reconciliation.
- Signed customer entitlements and renewal/cancellation lifecycle.
- Regional price books, taxes and payment-provider eligibility.

These items remain separate milestones. Do not collect customer payments until
the corresponding implementation, security review, legal review and tests exist.
