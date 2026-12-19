# Etapa 4 — WORLD BUSINESS OS

Status: tenant-scoped foundation, authenticated generic frontend console, CRM, finance invoice/journal primitives, project/task/calendar services, and typed products/quotes/orders, procurement/inventory, document/contract metadata services, and guarded workflow coordination implemented; specialized UX and external execution integrations remain in progress; external acceptance not run.
Target branch: `worldcore-development`.

## 20 functional workstreams

1. Business workspace profile and settings (business_profiles)
2. Customer CRM
3. Contact directory
4. Lead intake and qualification
5. Sales opportunities and pipeline
6. Projects and milestones
7. Tasks and assignments
8. Calendar and business events
9. Products and services catalogue
10. Quotes and proposals
11. Orders and fulfilment status
12. Invoices and receivables metadata
13. Expenses and approvals
14. Budgets and financial planning metadata
15. Vendors and supplier directory
16. Purchase orders
17. Inventory item catalogue
18. Documents and version metadata
19. Contracts and obligation metadata
20. Workflow definitions and governance

## Implemented foundation

- One tenant-scoped SQLite repository for the 20 resource families.
- Tenant ID is supplied by the authenticated organization access context, never by request payload.
- Existing account identity, organization membership and role authorization are reused.
- Resource-specific status allowlists and bounded JSON metadata.
- Optimistic version checks for updates to prevent silent overwrites.
- Append-only business audit events for create/update.
- Soft archive; no destructive delete endpoint.
- Search, status filter and bounded pagination.
- Credentials and payment-card fields are rejected from generic metadata.

## Important boundaries

This foundation does not claim to be a complete accounting ledger, tax engine, payment processor, e-signature service, stock valuation engine, calendar sync, external CRM connector or autonomous automation executor. Existing commerce, currency, jurisdiction and AI Workforce services remain authoritative for their domains. Monetary values must use integer minor units and an ISO currency code in future typed finance contracts; this generic metadata layer must not be used as a financial ledger.

## External acceptance checklist — not executed

- [ ] Organization A cannot read, update, archive or audit Organization B records.
- [ ] Personal account without organization membership cannot access organization resources.
- [ ] Viewer can read but cannot create or update.
- [ ] Member can create/update; admin-only governance remains separately enforced.
- [ ] All 20 resource types accept only their own status values.
- [ ] Invalid JSON values, oversized metadata, excessive nesting and secret-like fields are rejected.
- [ ] Concurrent updates with the same expected version produce one winner and one conflict.
- [ ] Audit events are tenant-filtered and cannot be changed through the API.
- [ ] Archive is non-destructive and version-checked.
- [ ] Fresh database and upgrade from the supported current schema work without data loss.
- [ ] API and frontend contracts match the deployed implementation.
- [ ] Security, accessibility, performance and migration review pass.

## Remaining implementation work

- Typed finance/ledger and invoice calculations with jurisdiction-aware tax review.
- CRM relationship graph, deduplication and consent/retention controls.
- Project assignment and due-date notifications.
- Warehouse/bin/lot/serial tracking, multi-warehouse transfers, supplier invoice reconciliation and replenishment automation.
- Quote/customer external acceptance portal and customer-facing order confirmation.
- Production binary storage adapter, malware scanning and retention.
- External contract signature-provider integration and cryptographic evidence verification.
- External workflow worker adapters, durable queue/dispatcher, scheduled triggers, downstream idempotency reconciliation and operational recovery.
- Specialized Business OS panels and role-aware UX beyond the generic CRUD console.
- Export, deletion, retention and audit review.
- Production PostgreSQL adapter and operational observability.

## Current integration gaps

- The backend routes are connected to the existing account session and organization membership authorization.
- The frontend now exposes registration/login, in-memory bearer session handling, organization selection/creation, and generic CRUD/search/archive for all 20 resource families. Session is intentionally not persisted in browser storage; users must sign in again after reload.
- The current frontend is a generic resource console, not yet a set of dedicated role-aware screens for every business process.
- CRM, finance, project/task/calendar and sales now have dedicated typed service modules and authenticated APIs. These are bounded foundations, not complete ERP-grade CRM, certified accounting, tax, inventory, procurement, contract signing or workflow execution engines.
- Sales APIs cover tenant products, quote snapshots, quote lifecycle and order lifecycle. They do not collect payments, calculate statutory tax or automatically issue invoices.
- Supply APIs cover tenant suppliers, inventory balances, purchase orders, partial receipts, append-only stock movements, idempotent partial receipts, versioned stock adjustments and stock reservations. They do not perform stock valuation, supplier payments, shipping or external ERP synchronization.
- Document & Contract Center APIs cover tenant-scoped document metadata, immutable file-version metadata, review/approval states, contract lifecycle, evidence references and contract obligations. Binary object storage, malware scanning, retention automation and verified e-signatures remain external integration work.
- Workflow Engine APIs cover versioned tenant workflows, capability grants, non-self approvals, idempotent run creation, ordered step claims, worker leases, bounded retries, cancellation and immutable audit. The module coordinates state only; external workers/adapters must execute actions and enforce provider-side idempotency.
- The console and new domain APIs have not been built or tested; API behavior, accessibility, responsive behavior and browser security remain pending external acceptance.
- Calendar timestamps are normalized to UTC before storage and interval queries to avoid incorrect lexical comparisons across differing offsets.
