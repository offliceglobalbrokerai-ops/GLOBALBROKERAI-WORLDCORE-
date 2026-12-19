# WORLD DOCUMENT & CONTRACT CENTER — implementation and acceptance

Status: metadata/domain implementation committed; external storage adapter integration, UI and acceptance testing remain pending.
Target branch: `worldcore-development`.

## Delivered capabilities

### Document registry
- Organization-scoped document records with title, category, description and lifecycle.
- Immutable document-version records with file name, media type, byte size, SHA-256 digest and opaque storage-adapter key.
- Optimistic concurrency for adding file versions and changing document workflow state.
- Document lifecycle: draft → review → approved → archived, with permitted return from review to draft.
- Approval requires a recorded approval evidence reference and actor attribution.
- Version and audit history are append-only and protected against update/delete.

### Contract register
- Organization-scoped contract number, title, counterparty reference and optional linked document.
- Optional value stored as integer minor currency units paired with an approved ISO currency.
- Optional effective dates with strict ISO calendar-date validation.
- Version-checked contract lifecycle: draft → review → approved → active → expired/terminated → archived.
- Approval requires an approval evidence reference.
- Activation requires a signature evidence reference.
- Evidence references are records supplied by an authorized workflow; this module does not cryptographically verify signatures or certify legal validity.

### Contract obligations
- Contract-linked obligations with responsible-party reference and due date.
- Status transitions: open → in_progress → fulfilled/waived; in_progress may return to open.
- Fulfilment requires a recorded evidence reference.
- Tenant-scoped listing and optimistic version checks.

### Security and integrity
- All API access reuses account authentication and organization role authorization.
- Tenant IDs are derived from the authenticated organization access context, not request payloads.
- Composite tenant foreign keys prevent cross-organization document/contract references.
- Immutable file-version and audit records.
- Storage keys are opaque identifiers; absolute paths, URL-shaped keys and path traversal are rejected.
- Maximum declared binary size is 250 MiB. The API stores metadata only; it does not accept or persist file bytes.

## API routes

- `POST /organizations/{organization_id}/documents`
- `GET /organizations/{organization_id}/documents`
- `GET /organizations/{organization_id}/documents/{document_id}/versions`
- `POST /organizations/{organization_id}/documents/{document_id}/versions`
- `PATCH /organizations/{organization_id}/documents/{document_id}/status`
- `GET /organizations/{organization_id}/documents/audit/{entity_type}/{entity_id}`
- `POST /organizations/{organization_id}/contracts`
- `GET /organizations/{organization_id}/contracts`
- `PATCH /organizations/{organization_id}/contracts/{contract_id}/status`
- `POST /organizations/{organization_id}/contracts/{contract_id}/obligations`
- `GET /organizations/{organization_id}/contracts/{contract_id}/obligations`
- `PATCH /organizations/{organization_id}/contracts/obligations/{obligation_id}`

## Explicit implementation boundaries

- No binary upload/download endpoint or production object-storage provider is included. A separate adapter must upload/download bytes, enforce tenant-scoped object ACLs, verify the actual SHA-256 and size, encrypt at rest, and provide durable retention.
- No malware scanning, content disarm/reconstruction, DLP, legal hold, retention scheduler or deletion workflow is included.
- No e-signature provider integration, certificate validation, timestamp authority, signer identity proofing or cryptographic signature verification is included.
- Evidence references are traceability metadata, not proof that an external action actually occurred.
- No contract template generation, clause library, negotiation redlining, e-sign workflow or jurisdictional legal advice is included.
- No specialized frontend screens are included.
- The module is not a certified records-management or legal-compliance system.

## External acceptance checklist — not executed

- [ ] Tenant A cannot list, version, transition or audit Tenant B documents.
- [ ] Tenant A cannot link Tenant B documents to contracts or access Tenant B obligations.
- [ ] Invalid file names, storage keys, digests, media types and sizes are rejected.
- [ ] File versions cannot be updated/deleted and duplicate storage keys are rejected.
- [ ] Stale file-version and document-state versions are rejected.
- [ ] Document approval is blocked without approval evidence.
- [ ] Contract approval is blocked without approval evidence.
- [ ] Contract activation is blocked without signature evidence.
- [ ] Invalid contract lifecycle transitions and stale versions are rejected.
- [ ] Obligation fulfilment is blocked without evidence.
- [ ] Audit history cannot be updated/deleted.
- [ ] Duplicate contract numbers are rejected within a tenant.
- [ ] Database migration, concurrency, storage adapter, malware scanning, encryption, backup/restore and retention behavior are externally reviewed.
- [ ] Role authorization, API privacy, accessibility and performance are externally accepted.

No build, unit/integration/browser/security test or GitHub Actions workflow was run for this change.
