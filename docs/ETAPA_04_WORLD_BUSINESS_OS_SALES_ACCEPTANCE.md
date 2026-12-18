# WORLD BUSINESS OS — Products, quotes and orders acceptance extension

Status: implementation committed; all scenarios are pending external execution.
Target branch: `worldcore-development`.

## Delivered implementation

- Organization-scoped product/service records with unique SKU per organization.
- Active/inactive product lifecycle with optimistic version checks.
- Quotes snapshot product description, SKU, quantity, unit price, line net and explicit tax amount.
- Integer minor-unit amounts and one ISO-style currency per quote/order.
- Quote state transitions: draft → sent → accepted/rejected/expired.
- Sending a quote requires a tax-review evidence reference; the platform does not calculate statutory tax.
- Only an accepted quote can become an order.
- One order per quote is enforced; repeated conversion returns the already-created order.
- Order state transitions: placed → confirmed → fulfilled, or cancellation from placed/confirmed.
- Tenant-scoped reads/writes and append-only sales activity records.
- API authorization reuses the existing authenticated organization access context.

## API

- `POST /organizations/{organization_id}/sales/products`
- `GET /organizations/{organization_id}/sales/products`
- `PATCH /organizations/{organization_id}/sales/products/{product_id}/status`
- `POST /organizations/{organization_id}/sales/quotes`
- `GET /organizations/{organization_id}/sales/quotes`
- `PATCH /organizations/{organization_id}/sales/quotes/{quote_id}/status`
- `POST /organizations/{organization_id}/sales/quotes/{quote_id}/orders`
- `GET /organizations/{organization_id}/sales/orders`
- `PATCH /organizations/{organization_id}/sales/orders/{order_id}/status`
- `GET /organizations/{organization_id}/sales/{entity_type}/{entity_id}/audit`

## Boundaries

- This is not a payment checkout, payment processor, subscription manager or fulfilment integration.
- It does not automatically create or issue finance invoices. Finance invoices remain in the authoritative finance module and require their own tax review reference.
- Tax amounts are explicit input values. The tax evidence reference is governance metadata, not proof of legal correctness.
- No stock reservation, stock movement, shipping, refunds, payment allocation or external accounting sync is implemented.
- Currency metadata must already be independently approved before product/quote creation through the API.
- Product catalogue is tenant business inventory, separate from the provider-neutral platform offering catalogue and regional price books.

## External acceptance scenarios

- [ ] Tenant A cannot list, read, quote or order Tenant B products or records.
- [ ] Duplicate SKU and quote/order numbers are rejected within a tenant.
- [ ] Inactive products cannot be added to new quotes.
- [ ] Mixed currencies are rejected.
- [ ] Boolean, float, negative and oversized monetary values are rejected.
- [ ] Quote totals and immutable line snapshots match the accepted source product values.
- [ ] A quote cannot be sent without tax-review evidence.
- [ ] Invalid quote transitions and stale versions are rejected.
- [ ] Only accepted quotes can become orders.
- [ ] Repeated quote-to-order conversion cannot create duplicate orders.
- [ ] Invalid order transitions and stale versions are rejected.
- [ ] Sales audit history is tenant-scoped and records each lifecycle change.
- [ ] Role authorization, accessibility, API privacy and performance are reviewed.

No build, test, browser test, security test or GitHub Actions workflow was run for this change.
