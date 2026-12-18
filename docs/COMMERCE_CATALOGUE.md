# Commercial catalogue and customer accounts

## Purpose

The commercial catalogue is the provider-neutral source of product identifiers and
their release status. It is not a payment processor, subscription manager, invoice
engine or proof that a feature is production-ready.

## Customer account model

`worldcore/commerce_accounts.py` adds a separate commercial profile linked to an
existing principal:
- `person` references an authenticated user identifier.
- `business` references an organization identifier.
- One profile is permitted per principal type and identifier.
- Country, locale and currency preferences are normalized and syntax-checked.
- Optional billing contact fields are stored separately from login credentials.

This is a persistence layer only. It does not authenticate the principal, establish
that an organization exists, authorize access, or prove that a caller may read or
change a profile. API routes derive the principal from the authenticated session and verify organization
membership/role server-side. Do not trust principal IDs or tenant scope supplied by an
untrusted request body.

Tax identifiers, payment credentials and card data are intentionally not collected.
Country/currency syntax checks do not establish legal, tax or payment-provider
eligibility. A later regional rules layer must validate those rules using maintained,
versioned jurisdiction data.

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
| Personal Workspace | Individuals, professionals | Subscription | Planned |
| Jurisdiction and Compliance Packs | Businesses, enterprises, institutions, platforms | Contract | Planned |
| White-label and Platform Partnerships | Platforms, enterprises, institutions, partners | Contract | Planned |

## Sale safety and Free Core

Only entries marked available pass `require_sellable`. Planned offerings cannot
be sold. Free Core remains permanently free and does not require billing, remote
licence validation or a payment provider. Premium cancellation must never disable
Free Core or lock local customer data.

## Public product catalogue API

/commerce/offerings is a read-only public endpoint backed directly by the provider-neutral
catalogue in `worldcore/commerce_catalog.py`. It returns the offering records,
the identifiers currently marked sellable, and an explicit `checkout_enabled: false`
flag. Only Free Core is currently sellable. Planned offerings are visible for
discovery but cannot be purchased. This endpoint does not create orders, accept
payments, or grant premium entitlements.

## Authenticated API

The API now supports personal account creation/read/update at `/commerce/account`
and business account creation/read/update at
`/organizations/{organization_id}/commerce-account`. Personal profiles derive the
principal from the authenticated account session. Business profile creation and
updates require organization admin access; reads require membership. Organization
IDs in these routes are path selectors only and are checked against the caller's
membership before data is returned. These endpoints do not process payments.

## Authenticated pre-release enquiries

Customers with an authenticated session and an existing personal commerce profile can submit a non-binding enquiry for a planned offering through `POST /commerce/enquiries`, list their own enquiries through `GET /commerce/enquiries`, and read an individual enquiry through `GET /commerce/enquiries/{enquiry_id}`. Organization administrators can submit enquiries through `POST /organizations/{organization_id}/commerce-enquiries`; organization members can list and read that organization's enquiries through the matching GET routes. Customer IDs are resolved from server-side commerce profiles, not request payloads. Organization access is checked on every route, and detail reads are customer-scoped. Enquiries cannot be submitted for Free Core or offerings that are unknown, available, beta or retired. These routes do not create orders or accept payment.

## Not implemented yet

- Quotes, checkout, orders, subscriptions, invoices, credits and refunds.
- Payment provider integrations, usage metering and reconciliation.
- Signed customer entitlements and renewal/cancellation lifecycle.
- Tax calculation/collection, tax remittance, payment-provider integrations and eligibility automation.
- Checkout, orders, subscriptions, invoices, credits, refunds and reconciliation.

Do not collect customer payments until these components, security review, legal
review and tests exist.


## Non-binding pre-release enquiries

`worldcore/commerce_enquiries.py` stores a customer's request to be contacted
about a planned offering. It is intentionally not an order, binding quote,
subscription, checkout session or payment record.

- Enquiries require an existing customer ID at the service boundary.
- Planned offerings may receive enquiries; unknown, available Free Core, beta
  and retired offerings are rejected.
- Records are scoped on customer reads and have a bounded message length.
- Status values are limited to open, qualified, closed and withdrawn.
- No payment details, tax identifiers, prices or billing credentials are stored.

The store is exposed through authenticated personal-customer routes, organization routes that verify membership, and separate global-administrator routes for internal enquiry management. Status changes require the global_admin jurisdiction role and are recorded in an audit table. No customer payments should be collected through this component.


## Internal enquiry administration

Global administrators with the separate `global_admin` jurisdiction role can list and inspect
all enquiries through `/commerce/admin/enquiries`, update an enquiry status through
`PATCH /commerce/admin/enquiries/{enquiry_id}/status`, and inspect its status history
through `/commerce/admin/enquiries/{enquiry_id}/audit`. These routes require an active
authenticated account and the global role; organization membership alone is not enough.
The deployment must bootstrap at least one active global administrator by setting
`WORLDCORE_JURISDICTION_ADMINS` to a comma-separated list of account user IDs before
starting the service. Without that bootstrap, the internal management endpoints remain
unavailable to ordinary accounts.
Every actual status transition stores the actor, previous status, new status and timestamp
in the same SQLite transaction as the update. Repeating the current status creates no
duplicate audit event. Enquiry statuses remain non-commercial workflow states and cannot
represent an order, payment or completed sale.

## Regional price books and country readiness

`worldcore/commerce_pricing.py` provides versioned price drafts by offering, country,
subnational jurisdiction, currency and billing interval. Amounts are stored as integer
minor units; the API does not perform exchange-rate conversion or calculate taxes. The Free Core is explicitly excluded
from price creation and publication.

- Draft creation requires a global administrator.
- Price approval requires a different global administrator/reviewer and separate evidence
  references for sales eligibility, tax review and payment configuration.
- Activation requires a separate actor, an already approved price, an offering whose
  catalogue status is `available`, active reviewed currency metadata, all three country
  readiness rules for that exact jurisdiction set to allow, and an effective date window.
- A draft or approved price is never returned by the public price endpoint.
- Public lookup requires an exact offering, country, jurisdiction and currency match;
  there is no silent country fallback or currency conversion.
- When an offering is planned, its price cannot be activated or published.
- Evidence references are recorded for governance; the service does not independently
  validate external legal opinions, tax registrations or payment-provider contracts.

`GET /commerce/region-readiness/{country_code}` evaluates three versioned rules:
`commerce.sales`, `commerce.tax` and `commerce.payments`.
Missing, inactive, expired or overdue rules produce `manual_review_required`.
An explicit deny blocks readiness. Even when all three rules allow, the endpoint does
not certify legal compliance. Because the endpoint has no offering/currency selector, it reports price-book evaluation as not checked; a specific price must be looked up separately.

Administrative endpoints:
- `POST /commerce/admin/prices` creates a draft.
- `GET /commerce/admin/prices` lists price records for global admins/reviewers/auditors.
- `POST /commerce/admin/prices/{price_id}/approve` records independent review.
- `POST /commerce/admin/prices/{price_id}/activate` activates an eligible approved price.
- `GET /commerce/admin/prices/{price_id}/audit` reads the transactional price lifecycle history.
- `GET /commerce/prices/{offering_id}?country_code=...&currency_code=...&jurisdiction_code=...` exposes active prices only.

No actual regional prices, tax rates, exchange rates or country approvals are seeded by this
implementation. It creates the governance and storage workflow; commercial activation
requires real, independently reviewed data. Currency metadata source references are
recorded but the service does not independently verify the official ISO 4217 source.

## Currency metadata registry

`worldcore/currency_registry.py` stores versioned currency metadata, including the
minor-unit exponent. The platform does not assume every currency uses two decimal places.
Currency records start as drafts and require a different global administrator/reviewer
to approve them against a source reference. The active metadata version is exposed publicly;
drafts are not used by price creation. Replacing a currency version retires the previous
active version and records both transitions in the audit history.

- `POST /commerce/admin/currencies` creates a currency metadata draft.
- `POST /commerce/admin/currencies/{currency_code}/{version}/approve` approves it.
- `GET /commerce/admin/currencies` lists internal records.
- `GET /commerce/admin/currencies/{currency_code}/audit` reads lifecycle history.
- `GET /commerce/currencies/{currency_code}` returns approved active metadata only.

Regional price draft creation requires active reviewed currency metadata. Public price
responses include the currency minor-unit exponent. Price activation also requires the selected jurisdiction's active sales, tax and payment
rules to all explicitly allow the offering.
Missing or overdue regional rules block activation; they are not treated as approval.