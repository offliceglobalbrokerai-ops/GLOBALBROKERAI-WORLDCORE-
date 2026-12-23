# Chapter 02 — WORLD PLUGIN MARKETPLACE X
## Global service catalogue, publisher lifecycle and commercial ledger

**Status:** implementation chapter; SQLite marketplace foundation exists, payment settlement, payout and runtime isolation remain external gated integrations.
**Package:** `worldcore.plugins`
**Primary service:** `PluginMarketplace`

## 1. Purpose

WORLD PLUGIN MARKETPLACE X is the governed distribution layer for WORLDCORE extensions and customer-facing services. It connects customers, independent publishers and platform operators while keeping catalogue discovery, package trust, runtime permission, payment settlement and payout as separate responsibilities.

The marketplace is intended for a global consumer and business ecosystem. It must support country-aware discovery, localized descriptions, currencies and lawful availability without assuming that every service is available in every market.

## 2. Marketplace roles

- **Customer:** discovers services, reviews capabilities and price, purchases or subscribes, manages access and requests cancellation/refund through the applicable payment provider.
- **Publisher:** submits packages, versions, descriptions, pricing and provenance; views review feedback and verified sales.
- **Reviewer:** evaluates package metadata, provenance, declared permissions, security evidence and policy compliance.
- **Platform operator:** manages categories, market availability, fee policy, abuse response and audit.
- **Runtime operator:** separately approves and enforces execution permissions and isolation. Marketplace publication alone never grants execution.

Role checks must be enforced by the authenticated API layer before calling marketplace write methods. Never trust a publisher/reviewer ID supplied by an unauthenticated client.

## 3. Listing and package lifecycle

A listing follows an explicit state machine:

`draft (client-side) → pending_review → approved → published`

Alternative terminal or moderation states are `rejected`, `suspended` and `withdrawn`.

Rules:
- Each plugin ID/version pair is unique and immutable after submission.
- Submission validates the package manifest, publisher identity, title, summary, category, currency, integer minor-unit price and billing period.
- A free listing has zero price and `free` billing period. A paid listing has a positive price and one-time/monthly/yearly period.
- Review is a separate action from publication. Only an approved listing can be published.
- Suspension removes a published listing from discovery. It does not silently erase the audit history.
- Withdrawal is restricted to the owning publisher and permitted lifecycle states.
- New package versions are submitted and reviewed independently.

The current SQLite foundation implements submission, moderation, publication, suspension, withdrawal, published-only browsing, immutable version uniqueness and a transaction ledger. The caller remains responsible for authentication, role checks and package security scanning.

## 4. Customer discovery experience

Every listing shown to a customer must expose:
- service name, publisher and version;
- concise summary and detailed capability description;
- category and supported countries/markets;
- required permissions and data categories;
- integration mode and external dependencies;
- price, currency, billing period, taxes/fees disclosure where applicable;
- compatibility and support status;
- privacy policy, terms, support and cancellation route;
- security/review status with precise meaning.

Filters include category, language, market, customer type, compatibility, price model and permission sensitivity. Search results contain only published and currently available listings. Do not imply that a listing is safe merely because it passed catalogue moderation.

Localization must keep canonical IDs and source amounts stable. Store money as integer minor units with an ISO currency code; never use floating-point values for prices or ledger arithmetic. Country-specific tax and consumer rights are resolved by the commerce layer, not guessed by the catalogue.

## 5. Publisher onboarding

1. Authenticate publisher and verify account/organization ownership.
2. Collect publisher profile, legal contact and payout eligibility separately.
3. Validate package manifest, semantic version, permissions, entry points and dependency declarations.
4. Require source/provenance and license declarations for distributable assets.
5. Run static analysis, dependency and malware scanning in a restricted build environment.
6. Generate a signed immutable artifact and digest.
7. Submit listing metadata and artifact evidence for moderation.
8. Reviewer records approve/reject with an auditable reason.
9. Publish only after all mandatory gates pass.
10. Monitor reports, vulnerabilities, updates and compatibility.

A reviewer approval is not a cryptographic signature, malware guarantee or runtime certification. Those are independent gates.

## 6. Package trust and runtime boundary

The marketplace must not execute submitted code during listing, review or browsing. Package scanning occurs in an isolated build service with no production credentials and no unrestricted network access.

Before runtime installation:
- verify publisher signature and artifact digest;
- verify manifest schema and package/version identity;
- compare requested permissions with policy and customer consent;
- resolve dependencies from approved sources and pin versions;
- enforce tenant isolation, resource limits and filesystem/network restrictions;
- log install, upgrade, disable and uninstall events;
- support revocation and emergency suspension.

The marketplace module does not own arbitrary code execution, credentials, tenant secrets or the sandbox boundary. Runtime permission is granted by a separate policy service.

## 7. Pricing and commercial model

Supported billing periods are free, one-time, monthly and yearly. Prices are stored as integer minor units and an ISO 4217 currency code. The current module validates a bounded currency allow-list and a configurable platform fee in basis points.

Commercial rules:
- show the customer the currency and billing interval before checkout;
- do not convert currencies using stale or invented rates;
- do not mark a purchase paid from a browser redirect alone;
- accept settlement only from a verified payment-provider event;
- verify provider signature, event identity, amount, currency, customer and listing version;
- make event processing idempotent;
- distinguish gross sale, platform fee, publisher net, tax, refund, chargeback and payout;
- never equate a recorded sale with money transferred to a publisher.

The current `record_settled_sale` method is a ledger-ingestion boundary: its caller must verify settlement before calling it. It records a provider transaction once and computes the platform fee/publisher net split. It does not charge customers or transfer payouts.

## 8. Ledger and reconciliation

Ledger rows use immutable provider transaction IDs and integer minor units. Each settled sale records plugin ID/version, publisher, gross amount, platform fee, publisher net, currency and timestamp.

Production commerce must add:
- verified provider webhook inbox and signature validation;
- event deduplication and replay protection;
- refund and chargeback entries as separate compensating records;
- payout batches with provider references and reconciliation status;
- accounting exports and jurisdiction-specific tax records;
- customer invoices/receipts and publisher statements;
- reconciliation reports for provider settlement versus internal ledger.

Do not edit historical sale rows to represent refunds. Use append-only compensating events and preserve a traceable relationship to the original transaction.

## 9. Data model and boundaries

Current core tables:
- `plugin_marketplace_listings`: immutable plugin/version listing, publisher, manifest, price, currency, billing period and moderation status;
- `plugin_marketplace_sales`: unique settled provider transaction, gross, fee, net and currency.

Future commerce-owned records must separately represent customer orders, subscriptions, entitlements, payment events, refunds, disputes, payout batches and tax documents. The marketplace must not become the source of truth for bank credentials, payment tokens or subscription billing state.

SQLite is suitable for the current local-first core and tests. Multi-instance production deployments require an explicitly selected transactional database, migration strategy, backup/restore drills and concurrency testing; do not silently assume SQLite is a distributed database.

## 10. API contract and authorization

The service layer exposes operations equivalent to:
- submit listing;
- review pending listing;
- publish approved listing;
- suspend published listing;
- withdraw an owned listing;
- get listing;
- browse published listings with category/query/limit/offset;
- record a provider-verified settled sale;
- summarize recorded revenue by currency and publisher.

The API layer must:
- authenticate every request;
- derive publisher/reviewer/customer identity from the session;
- enforce role and organization ownership;
- validate request schemas and bound pagination;
- rate-limit submission, search and moderation endpoints;
- avoid leaking private review notes or publisher-only financial data;
- audit moderation and commercial mutations;
- expose customer prices only for published listings available in the user's market.

## 11. Abuse, safety and support

Provide reporting and takedown workflows for malware, impersonation, license violations, privacy violations, fraud and misleading claims. Suspended listings must stop new discovery and new installs according to policy; existing installations need a separately managed disable/update decision. Preserve evidence and audit history. Provide an appeal path and documented response ownership.

A marketplace review badge must say exactly what was checked (metadata, license, static scan, manual review, runtime certification). Never display a generic “secure” badge without a defined evidence standard.

## 12. Verification and release gates

Required tests:
- invalid IDs, text lengths, manifest schema and duplicate plugin versions;
- currency, integer minor units, zero/free and paid billing-period invariants;
- legal lifecycle transitions and unauthorized publisher/reviewer attempts at API level;
- published-only browse and bounded pagination;
- platform fee boundary values and deterministic rounding;
- duplicate provider transaction rejection and currency/listing mismatch;
- concurrent submission and ledger writes;
- webhook signature, replay, idempotency and settlement verification in commerce integration;
- refund/chargeback reconciliation and payout state machine;
- artifact signature, digest, dependency and sandbox enforcement;
- market availability, localization and customer entitlement checks.

Run locally:
```sh
python -m pytest -q tests/test_plugin_marketplace.py
python -m ruff check worldcore/plugins/marketplace.py tests/test_plugin_marketplace.py
```

No GitHub Actions workflow is required. A passing marketplace unit suite does not certify payment-provider integration, legal compliance, package safety or publisher payouts.

## 13. Delivery definition

This chapter is complete as a service contract when listing lifecycle, publisher/reviewer roles, discovery, package trust, price representation, ledger boundaries and release gates are implemented and tested. Production launch additionally requires verified payment webhooks, refunds, subscriptions, payouts, accounting, market/legal review and runtime isolation. Until those systems pass, the marketplace must label commerce and execution capabilities as unavailable or pending integration rather than imply they are live.
