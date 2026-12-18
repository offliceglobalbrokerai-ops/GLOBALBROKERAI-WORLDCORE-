# WORLD BUSINESS OS — External Acceptance Matrix

The current API/store foundation exposes 20 organization-scoped business resource families. The following matrix maps each workstream to its resource type and marks all live behavioral checks as pending. Do not mark an item passed until an external test report records environment, version, evidence and reviewer.

| # | Workstream | Resource type | Implementation foundation | External check |
|---:|---|---|---|---|
| 1 | Business workspace profile | customers/workspace metadata | Shared tenant records; dedicated profile contract pending | Pending |
| 2 | Customer CRM | customers | CRUD metadata and status lifecycle | Pending |
| 3 | Contact directory | contacts | CRUD metadata and status lifecycle | Pending |
| 4 | Lead intake | leads | Qualification statuses | Pending |
| 5 | Sales opportunities | opportunities | Pipeline statuses | Pending |
| 6 | Projects | projects | Lifecycle and versioning | Pending |
| 7 | Tasks | tasks | Work status lifecycle | Pending |
| 8 | Calendar | calendar_events | Event status lifecycle | Pending |
| 9 | Products/services | products_services | Catalogue metadata lifecycle | Pending |
| 10 | Quotes | quotes | Quote lifecycle metadata | Pending |
| 11 | Orders | orders | Order lifecycle metadata | Pending |
| 12 | Invoices | invoices | Invoice status metadata only; no ledger/payment | Pending |
| 13 | Expenses | expenses | Approval status metadata only | Pending |
| 14 | Budgets | budgets | Budget lifecycle metadata only | Pending |
| 15 | Vendors | vendors | Supplier directory metadata | Pending |
| 16 | Purchase orders | purchase_orders | Purchase lifecycle metadata | Pending |
| 17 | Inventory | inventory_items | Item catalogue only; no stock valuation | Pending |
| 18 | Documents | documents | Metadata only; no binary storage | Pending |
| 19 | Contracts | contracts | Lifecycle metadata only; no e-signature | Pending |
| 20 | Workflows and notes | workflows, notes | Definitions/status and notes metadata; no autonomous execution | Pending |

## Required cross-cutting checks

- Tenant isolation for all methods and routes.
- Organization role checks and read-only viewer behavior.
- Optimistic concurrency/version conflicts.
- Audit completeness and tenant isolation.
- Payload size, JSON depth, secret-field and invalid-status validation.
- Migration safety, backup/restore and PostgreSQL compatibility.
- Accessibility, localization, responsive frontend and API contract verification.
- No payment, tax, legal signature or external side effect is represented as completed without its dedicated adapter and evidence.

Builds and tests have intentionally not been run as requested.
