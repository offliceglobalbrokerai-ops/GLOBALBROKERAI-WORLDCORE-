# Etapa 4 — WORLD BUSINESS OS

Status: implementation foundation in progress; external acceptance not run.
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
- Document binary storage adapter, malware scanning and retention.
- Contract signature-provider evidence and obligation tracking.
- Workflow execution engine with explicit capability grants, approval gates and idempotency.
- Business OS frontend panels and role-aware UX.
- Export, deletion, retention and audit review.
- Production PostgreSQL adapter and operational observability.

## Current integration gaps

- The backend routes are connected to the existing account session and organization membership authorization.
- The current frontend does not yet expose an authenticated account/session flow for these organization routes. A Business OS screen must be added together with a real token lifecycle; do not ship a UI that silently calls protected endpoints without a session.
- The typed business rules listed above are still resource metadata contracts, not complete CRM, project management, accounting, procurement, contract signing or workflow execution engines.
