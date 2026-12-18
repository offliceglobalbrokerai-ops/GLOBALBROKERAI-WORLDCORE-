# WORLD BUSINESS OS — Finance core acceptance extension

Status: implementation added; all scenarios below are pending external execution.
Target branch: `worldcore-development`.

## Delivered scope

- Organization-scoped invoice drafts with unique invoice numbers per tenant.
- ISO-style three-letter currency codes and integer minor-unit amounts only.
- Bounded invoice line count, line descriptions and amount ceilings.
- Explicit due dates and optional customer references.
- Invoice issuance requires a non-empty tax review evidence reference.
- Issuance posts one balanced, single-currency double-entry journal entry.
- Journal headers, journal lines and finance audit events are protected against UPDATE and DELETE by SQLite triggers.
- All reads and writes are tenant-scoped.
- Existing organization membership authorization is reused by the API.

## API

- `POST /organizations/{organization_id}/finance/invoices` — create draft.
- `GET /organizations/{organization_id}/finance/invoices` — list drafts/issued invoices.
- `GET /organizations/{organization_id}/finance/invoices/{invoice_id}` — invoice detail.
- `POST /organizations/{organization_id}/finance/invoices/{invoice_id}/issue` — issue and post journal.
- `GET /organizations/{organization_id}/finance/journal/{journal_entry_id}` — read immutable journal.
- `GET /organizations/{organization_id}/finance/invoices/{invoice_id}/audit` — invoice audit history.

## Accounting and legal boundaries

- Amounts are integer minor currency units; no binary floating point is accepted.
- Journal entries balance within one currency. No FX conversion or multi-currency consolidation is performed.
- Tax amounts are supplied by the caller as explicit line amounts. This module does not calculate statutory VAT/sales tax, determine place of supply, classify products, validate exemptions, or certify national compliance.
- Issuance requires a tax review reference but does not independently verify the referenced evidence.
- No payment collection, payment allocation, credit notes, refunds, receivables aging, bank reconciliation, statutory reporting, or external accounting export is included.
- The journal is an immutable posting primitive, not a complete certified accounting ledger.
- SQLite is the implemented persistence adapter; production PostgreSQL, backup/restore and operational controls remain open.

## External acceptance checklist

- [ ] Tenant A cannot list, read or issue Tenant B invoices.
- [ ] Duplicate invoice numbers are rejected within a tenant but allowed across tenants.
- [ ] Float, negative, zero, oversized and malformed monetary values are rejected.
- [ ] Invalid currency and due-date formats are rejected.
- [ ] Draft creation does not create journal entries.
- [ ] Issuance without tax review evidence is rejected.
- [ ] Issuance creates exactly one balanced journal per invoice.
- [ ] Repeated issuance is rejected and cannot duplicate journal postings.
- [ ] Journal entries and lines reject UPDATE and DELETE.
- [ ] Audit events reject UPDATE and DELETE.
- [ ] Viewer/member/admin/owner permissions are verified through the API.
- [ ] Concurrent issue attempts result in one successful posting.
- [ ] API authorization, privacy, accessibility and performance are reviewed.

No build, test, browser test, security test or GitHub Actions workflow was run for this change.


## Frontend acceptance extension

- [ ] Selecting "Faktury" opens the typed finance workspace rather than the generic metadata editor.
- [ ] A user can create a draft with invoice number, customer reference, ISO currency, due date and one invoice line.
- [ ] The list displays draft/issued state, net, tax, total and journal reference.
- [ ] A draft cannot be issued from the UI without a tax-review reference.
- [ ] A member/viewer receives the correct authorization response when attempting issuance; an authorized organization administrator can issue.
- [ ] Refresh reloads the invoice list from the authenticated API.
- [ ] Mobile layout and keyboard/accessibility behavior are verified.


- Invoice creation is rejected unless the selected currency has active, independently approved metadata in the global currency registry.
- The UI displays integer minor units without assuming a fixed two-decimal currency exponent.
