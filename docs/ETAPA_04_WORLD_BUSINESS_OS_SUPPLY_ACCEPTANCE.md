# WORLD BUSINESS OS — Procurement & Inventory acceptance extension

Status: implementation committed; all acceptance scenarios are pending external execution.
Target branch: `worldcore-development`.

## Delivered

- Tenant-scoped supplier directory with organization-unique supplier codes.
- Tenant-scoped inventory item catalogue with unit, reorder point, on-hand, reserved and available quantities.
- Purchase orders with supplier, ISO currency code, expected delivery timestamp, line quantities and integer minor-unit unit costs.
- Purchase-order lifecycle: draft → submitted → partially_received → received; cancellation is available before completion.
- Partial receipts are supported and increase inventory only by the quantity actually received.
- Each receipt requires a tenant/purchase-order-scoped idempotency reference; replaying the same reference and payload does not receive stock twice, while reusing the reference with a different payload is rejected.
- Every receipt creates an append-only stock movement.
- Versioned manual stock adjustments require a reason and cannot reduce on-hand stock below active reservations.
- Stock reservations check available quantity and prevent over-reservation.
- Reservations can be released without consuming stock or fulfilled, which decreases physical and reserved stock atomically.
- Organization membership and role authorization are applied by the API; tenant IDs come only from the authenticated access context.
- Append-only supply audit events and stock movement records.

## API

- `POST /organizations/{organization_id}/supply/vendors`
- `GET /organizations/{organization_id}/supply/vendors`
- `POST /organizations/{organization_id}/supply/inventory`
- `GET /organizations/{organization_id}/supply/inventory`
- `POST /organizations/{organization_id}/supply/purchase-orders`
- `GET /organizations/{organization_id}/supply/purchase-orders`
- `PATCH /organizations/{organization_id}/supply/purchase-orders/{purchase_order_id}/status`
- `POST /organizations/{organization_id}/supply/purchase-orders/{purchase_order_id}/receipts`
- `POST /organizations/{organization_id}/supply/inventory/{item_id}/adjustments`
- `POST /organizations/{organization_id}/supply/reservations`
- `PATCH /organizations/{organization_id}/supply/reservations/{reservation_id}`
- `GET /organizations/{organization_id}/supply/inventory/{item_id}/movements`
- `GET /organizations/{organization_id}/supply/{entity_type}/{entity_id}/audit`

## Boundaries

- Inventory quantities are integer base units; fractional-unit products require a future explicit precision contract.
- Purchase-order line totals are recorded in minor currency units, but no tax, landed-cost, accounting valuation or supplier invoice reconciliation is calculated.
- This module does not pay suppliers, send purchase orders externally, perform EDI, manage shipping carriers, serial/lot/expiry tracking, warehouse bin locations, multi-warehouse transfers or automated replenishment.
- Reservations are operational stock holds, not payment authorizations or customer order fulfillment guarantees.
- Stock movement records are immutable. Corrections require a future explicit compensating-movement workflow, not editing history.
- No dedicated frontend procurement/inventory workspace is included in this implementation batch.

## External acceptance checklist

- [ ] Tenant A cannot list or mutate Tenant B suppliers, items, purchase orders, reservations or audit.
- [ ] Duplicate supplier codes, inventory SKUs and purchase-order numbers are rejected within a tenant.
- [ ] Purchase orders cannot reference another tenant's supplier or inventory item.
- [ ] Only submitted purchase orders accept receipts.
- [ ] Partial receipt updates the received quantity and on-hand stock exactly once.
- [ ] Replaying the same receipt reference and payload returns the existing result without double-counting; a changed payload with the same reference is rejected.
- [ ] Over-receipt and oversized quantities are rejected without partial writes.
- [ ] Purchase orders transition to partially_received and received only according to actual quantities.
- [ ] Versioned stock adjustments reject stale versions, overflow and any count below active reservations.
- [ ] Available stock equals on_hand minus reserved.
- [ ] Reservations cannot exceed available stock.
- [ ] Releasing a reservation restores availability without changing on-hand stock.
- [ ] Fulfilling a reservation decreases both on-hand and reserved stock atomically and creates a negative movement.
- [ ] Stale versions and invalid lifecycle transitions are rejected.
- [ ] Stock movement and audit history cannot be updated or deleted.
- [ ] Currency, role authorization, accessibility, API privacy, concurrency and database migration behavior are externally reviewed.

No build, unit/integration/browser/security test or GitHub Actions workflow was run for this change.
