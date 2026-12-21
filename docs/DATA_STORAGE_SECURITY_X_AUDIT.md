# DATA STORAGE SECURITY X – Repository Audit

Work package: GBAI-SEC-STORAGE-001
Audit branch: security/p0-hardening-20261221
Status: source inspection completed for the paths listed below; no runtime tests were run for this audit.
Scope: identify existing storage, upload, export and backup capabilities before implementation.

## 1. Audited source

- worldcore/app.py
- worldcore/database.py
- worldcore/organizations.py
- docs/TENANT_ISOLATION.md
- docs/DATA_STORAGE_SECURITY_X_SPEC.md

## 2. Findings

### F-01 – No general tenant file storage service found
The inspected application module imports and initializes task, organization, intelligence, PICO, plugin and business stores. The inspected routes include Intelligence CSV import/export. No general customer file upload/download/object storage service or tenant file metadata repository was found in the inspected source.

Impact: customer modules must not claim that generic file storage, object permissions or customer backup/restore are available. A dedicated storage service is required.

Severity: P1 for a future multi-customer release; not evidence of an exploitable existing upload route.

### F-02 – Tenant Intelligence CSV export is synchronous
Route: GET /organizations/{organization_id}/intelligence/export.csv.
The route authenticates an account, resolves viewer membership for the requested organization, lists records for that organization and returns CSV directly as an attachment.

Positive control: tenant membership is resolved before tenant-scoped record selection.

Gaps relative to the storage work package: no export job record, artifact lifecycle, expiry/revocation, per-download audit evidence or re-authorization of a retained artifact is visible in this route. The route returns the generated CSV immediately and does not create a durable tenant-bound export object.

Impact: acceptable as a bounded synchronous feature only if its data scope and response size remain constrained; it is not the export-job and artifact model specified in DATA_STORAGE_SECURITY_X_SPEC.md.

### F-03 – Legacy global Intelligence CSV export exists
Route: GET /intelligence/export.csv.
It reads the global IntelligenceStore listing and returns CSV. The route body itself does not resolve an account or tenant context. The application has a separate global control-plane middleware, so this audit does not conclude that the route is publicly reachable. Its exposure depends on that middleware and deployment configuration.

Required action: preserve the control-plane authorization boundary, add a regression test that an ordinary account cannot invoke the global export, and ensure the route is not published as a customer multi-tenant export.

### F-04 – Existing SQLite stores are module-specific
worldcore/database.py implements TaskStore with nullable tenant_id and exact tenant filtering. worldcore/organizations.py owns organization and membership tables. Neither inspected file implements stored object metadata, export jobs, backup manifests or restore staging.

Impact: reuse the existing database path and migration conventions where appropriate, but do not add file-storage behavior to TaskStore or duplicate organization membership logic.

### F-05 – Storage API and lifecycle remain unimplemented
No evidence was found in the inspected source for:
- object-level read/replace/delete permissions;
- bounded streaming uploads;
- tenant-bound durable export artifacts;
- backup encryption/key references;
- backup manifest verification;
- isolated restore staging and explicit promotion;
- storage audit events covering all object lifecycle operations.

This finding is limited to the inspected files and routes; it is not a claim that no related code exists anywhere in the repository.

## 3. Required implementation order

1. Inspect app factory database path wiring, auth/tenant resolver interfaces, audit conventions and migration tests.
2. Add a dedicated storage repository and additive schema migration.
3. Add a safe local filesystem adapter with server-generated keys, bounded streaming, symlink/path defenses and staging cleanup.
4. Implement object lifecycle methods and tenant authorization tests.
5. Add tenant export jobs and expiry/revocation; retain existing synchronous Intelligence CSV endpoint only as a documented bounded legacy path until safely migrated.
6. Add encrypted backup manifests and integrity verification through a key-provider interface; never store raw keys.
7. Add isolated restore staging, validation, explicit commit and rollback.
8. Add tests for cross-tenant access, traversal, symlinks, oversized/interrupted writes, concurrent replace, export expiry, backup tampering and restore isolation.
9. Run the offline suite locally and attach exact commit/runtime/command/exit evidence.

## 4. Release gate

Storage security is not complete until the implementation exists, all required tests pass in a real local run, the legacy global export authorization is verified, migrations preserve existing data, and a reviewer has examined the filesystem and key-management boundaries.

No GitHub Actions run, local test run, production deployment or independent security certification is claimed by this audit.


## 5. Implementation progress after audit

The following code has since been committed on the same security branch:
- worldcore/storage.py – local tenant-scoped object storage service and metadata/audit tables.
- worldcore/app.py – organization-scoped object API with account authentication and role checks.
- tests/test_storage.py – service regression tests.
- tests/test_storage_api.py – API regression tests.

The service enforces exact tenant predicates for local and organization scopes, generates opaque object keys, applies a configured maximum object size, stores a SHA-256 digest, rejects path-like client filenames, rejects symlinked storage directories/files, and retains deleted metadata as a tombstone.

The API currently supports create/list/read/delete. It does not yet support replace, object-level ACLs, durable exports, backup or restore. The JSON Base64 upload is not streaming and must not be described as a production streaming upload.

The files were fetched back from GitHub after commits and their presence/wiring was checked. Tests remain unexecuted; no PASS claim is made.


## 6. Subsequent implementation – streaming and CAS replacement

The storage API now accepts raw streamed request bodies instead of Base64 JSON for the primary POST endpoint. The service writes incoming chunks incrementally, enforces the configured maximum while consuming the stream, computes SHA-256, records a staging state and exposes the object only after successful completion.

A PUT endpoint now replaces an existing tenant object using an If-Match SHA-256 digest. It writes the replacement under a new opaque key and changes the metadata pointer only if the stored version still matches the caller's expected digest. Stale replacement attempts are rejected. The prior bytes are removed after the pointer switch; cleanup failure may leave an orphan and requires a later reconciliation mechanism.

Regression tests were added for chunked upload, oversize stream failure, raw API upload, API size rejection, successful replacement and stale-version rejection.

Important limitations: filesystem writes currently occur synchronously while the async request stream is consumed; downloads still buffer the object into memory; object-level ACLs, export jobs, backup encryption and restore remain unimplemented. These limitations must be addressed before production claims.

The source files and test definitions were fetched back from GitHub and statically inspected. Tests have not been run.


## 7. Implementation checkpoint – verified streaming downloads

Implemented on the audit branch:
- `LocalObjectStorage.open_object_stream()` performs tenant-scoped metadata lookup, no-follow descriptor opening, regular-file and size checks, a complete SHA-256 preflight, and bounded chunk iteration from the same open descriptor.
- The iterator checks file identity metadata during transfer and closes the descriptor in a `finally` block.
- The organization download route now uses `StreamingResponse`, returns Content-Length and SHA-256 ETag, adds `nosniff`, and encodes the stored filename with a safe ASCII fallback and RFC 5987 UTF-8 parameter.
- Service and API regression tests were added for chunk bounds, empty files, cross-tenant denial, tampering, filename handling and response headers.

The preflight verification pass trades additional disk reads/latency for integrity validation without buffering the object in memory. A mutation detected after HTTP headers are sent will terminate the response stream; the server cannot reliably replace it with a new HTTP error. Metadata checks are defense-in-depth, not a substitute for immutable storage or filesystem access isolation.

Verification status: changes were fetched back from GitHub and inspected at source level. No local pytest, compileall, ruff or runtime API test was executed. No GitHub Actions workflow was run.


## 8. Implementation checkpoint – object ACL

The security branch now includes an additive `object_permissions` table and tenant-bound object permission enforcement:
- Owner account access is preserved for objects it created.
- Organization admin/owner roles retain tenant-wide access.
- Other members/viewers have no implicit access to another account's objects.
- Explicit `read`, `write` and `delete` grants control read/download, replacement and deletion respectively.
- List results are filtered to objects owned by the account, explicitly readable, or visible to an admin/owner.
- Grant and revoke are audited. Grant endpoints require an organization admin and validate that the target principal is currently a member of the same organization.
- Revocation is checked on each request; no ACL cache is used.

The ACL is a narrowing control and cannot add organization membership or cross tenant boundaries. Local unassigned objects remain owner-only.

Regression definitions were added for default denial, explicit read/delete grants, tenant-bound grants and revocation. API-level multi-account regression tests and runtime tests remain outstanding. Files were fetched back and source-level wiring was inspected; no pytest, compileall, ruff or live API test was run.


## 9. Source correction – ACL revoke signature

A source re-read found a duplicate `actor_role` parameter in `LocalObjectStorage.revoke_permission()`, which made `worldcore/storage.py` syntactically invalid and prevented importing the storage module. The duplicate parameter was removed in commit `78b9997117888e35e2e2460e4380468aaa49da0d`. The corrected file was fetched back and its new blob SHA is `3d8213a60bfb07e214ebc791239b364c446dee0f`.

This is a source-level correction only. `compileall`, pytest, ruff and runtime API checks have not yet been executed. The export-job implementation remains outstanding; no durable export capability is claimed.
