# WORLD PLUGIN HUB X — Marketplace pilot

## What works in this pilot

The marketplace pilot is mounted inside the existing WORLDCORE API and reuses its
account bearer sessions. It does not create a second identity system.

- Providers can create and manage their own service listings.
- Authenticated customers can publish a demand/request.
- Providers can browse open demands and customers can browse active listings.
- A demand can be matched to active listings with the same category.
- A provider can register interest in a matching demand.
- A provider can submit one priced quote for their own listing and a matching open demand.
- The buyer who created the demand can accept one quote; acceptance creates a marketplace order record and rejects other pending quotes for that demand.
- Buyer and provider can inspect their own quotes and order records.
- A provider cannot respond to their own demand, respond using another provider's
  listing, or submit the same listing twice for one demand.

## API

All endpoints below require an existing WORLDCORE account bearer token:

| Method | Route | Purpose |
|---|---|---|
| POST | `/hub/listings` | Create a provider service listing |
| GET | `/hub/listings` | Browse active listings; optional `category` and `limit` |
| GET | `/hub/my/listings` | List the signed-in provider's listings |
| POST | `/hub/demands` | Publish a customer demand |
| GET | `/hub/demands` | Browse open demands; optional `category` and `limit` |
| GET | `/hub/my/demands` | List the signed-in buyer's demands |
| GET | `/hub/demands/{demand_id}/matches` | Match an open demand to listings by category |
| POST | `/hub/demands/{demand_id}/interests?listing_id=...` | Provider responds to a demand |
| GET | `/hub/my/interests` | List interests associated with the signed-in account |

Categories use lowercase URL-safe identifiers such as `web-development`,
`design`, `translation`, or `automation`. Currency is normalized to uppercase.
A quote must use the demand currency and cannot exceed the buyer's stated budget
when a budget is provided. Only the demand owner can accept a quote; acceptance
rejects other pending quotes for that demand.

## Commercial model and safe boundaries

This is an early matching and quote-acceptance pilot, not a payment marketplace.
Accepting a quote creates an internal order record with payment_status
`not_integrated`; it does not collect card data, process payments, hold funds,
provide escrow, issue invoices, calculate taxes, or guarantee that work will be
completed. Payment and delivery arrangements must be agreed directly by the
parties outside the platform until suitable provider integrations and safeguards
are implemented.

Listings are self-published and providers are not independently verified. Do not
display a verification badge or claim that a provider is vetted. Demand descriptions
are visible to authenticated marketplace users; users must not include passwords,
payment details, government identifiers, confidential client information, or other
sensitive data.

The current implementation does not yet include messaging, moderation queues,
provider identity checks, reviews, order cancellation/completion workflows,
dispute handling, refunds, payment-provider integration, commission collection,
rate limiting, email notifications, or production abuse monitoring. The SQLite implementation is suitable for local
development and controlled pilot testing, not global production traffic.

## Next release gates

1. Add provider/business profiles and explicit consent for contact sharing.
2. Add moderation, reporting, spam controls and provider verification states.
3. Add buyer-provider messaging with access controls and audit history.
4. Add order lifecycle, cancellation and dispute workflows.
5. Integrate a licensed payment service provider; never store raw card details.
6. Add tenant isolation, privacy retention controls, backups and security review.
7. Only then consider a controlled paid pilot and transaction fees.
