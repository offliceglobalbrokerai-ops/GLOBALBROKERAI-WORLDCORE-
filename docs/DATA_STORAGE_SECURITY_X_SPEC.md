# DATA STORAGE SECURITY X – Technical Manufacturing Specification

Work package: GBAI-SEC-STORAGE-001
Parent architecture: docs/TECHNOLOGY_MANUFACTURING_CONCEPT.md
Status: partial implementation. Local object service and organization API are committed; runtime test evidence is pending.
Security posture: deny by default; local-first; tenant isolation is mandatory for customer-facing use.

## 1. Purpose and boundaries

Provide one controlled storage boundary for customer files, exports and backup artifacts. Business modules must not construct storage paths, open tenant files directly, or authorize downloads themselves. They call the storage service with an authenticated principal and an explicit tenant context.

The initial implementation is local filesystem plus SQLite metadata. The interface must permit a later object-storage adapter without changing authorization semantics. Free Core must work offline and must not require billing, hosted storage, remote licensing or a cloud account.

This component does not execute uploaded content. It does not claim antivirus scanning, content safety, legal compliance, immutable/WORM storage or production disaster-recovery readiness unless those capabilities are separately implemented and verified.

## 2. Trust boundaries

- Client: untrusted filenames, media types, sizes, tenant identifiers and object identifiers.
- API authentication: establishes account identity; never accepts actor identity from request JSON.
- Tenant authorization: resolves organization membership and role from server-side records.
- Storage service: owns object keys, path resolution, streaming, integrity and lifecycle.
- Metadata database: records tenant ownership, state, hashes and audit events.
- Filesystem adapter: stores opaque-key files under a service-controlled root.
- Export/backup worker: receives a scoped job and must re-check authorization at execution and download.

No client-provided path, storage key, tenant_id or actor_id is authoritative.

## 3. Data model

### stored_objects
- object_id TEXT PRIMARY KEY; opaque random identifier.
- tenant_id TEXT NULL; NULL means local/unassigned only and is never visible to tenant APIs.
- owner_account_id TEXT NOT NULL.
- storage_key TEXT NOT NULL UNIQUE; server-generated opaque relative key.
- original_filename TEXT NOT NULL; display metadata only, never used as a path.
- media_type TEXT NOT NULL; untrusted hint, normalized and validated.
- size_bytes INTEGER NOT NULL CHECK(size_bytes >= 0).
- sha256 TEXT NOT NULL; lowercase 64-character digest.
- classification TEXT NOT NULL; e.g. public, internal, confidential, restricted.
- schema_version INTEGER NOT NULL.
- state TEXT NOT NULL; staging, active, quarantined, deleting, deleted, failed.
- created_at TEXT NOT NULL; updated_at TEXT NOT NULL.
- retention_until TEXT NULL.
- deleted_at TEXT NULL.

Indexes: (tenant_id, created_at), (tenant_id, owner_account_id), (tenant_id, state). Unique storage_key. Foreign keys to account/tenant tables only if those tables share the same database and stable identifiers; do not invent cross-database referential guarantees.

### object_permissions
- permission_id TEXT PRIMARY KEY.
- object_id TEXT NOT NULL.
- principal_type TEXT NOT NULL; account or organization_role.
- principal_id TEXT NOT NULL.
- permission TEXT NOT NULL; read, replace, export, delete.
- granted_by TEXT NOT NULL.
- created_at TEXT NOT NULL.
- UNIQUE(object_id, principal_type, principal_id, permission).

### export_jobs
- export_id TEXT PRIMARY KEY.
- tenant_id TEXT NULL.
- requested_by TEXT NOT NULL.
- scope_json TEXT NOT NULL; validated allowlisted export scope, not SQL or filesystem paths.
- state TEXT NOT NULL; queued, running, ready, expired, failed, revoked.
- created_at TEXT NOT NULL.
- expires_at TEXT NOT NULL.
- artifact_object_id TEXT NULL.
- artifact_sha256 TEXT NULL.
- failure_code TEXT NULL.

### backup_manifests
- backup_id TEXT PRIMARY KEY.
- tenant_id TEXT NULL.
- created_by TEXT NOT NULL.
- created_at TEXT NOT NULL.
- format_version INTEGER NOT NULL.
- encryption_algorithm TEXT NOT NULL.
- key_reference TEXT NOT NULL; reference only, never raw key material.
- artifact_storage_key TEXT NOT NULL.
- artifact_sha256 TEXT NOT NULL.
- state TEXT NOT NULL; staging, verified, retained, restore_staging, failed, expired.
- source_snapshot_id TEXT NOT NULL.

### storage_audit_events
- event_id TEXT PRIMARY KEY.
- tenant_id TEXT NULL.
- actor_id TEXT NOT NULL.
- object_id TEXT NULL.
- operation_id TEXT NOT NULL.
- action TEXT NOT NULL.
- result TEXT NOT NULL.
- reason_code TEXT NULL.
- occurred_at TEXT NOT NULL.
- correlation_id TEXT NOT NULL.
- metadata_json TEXT NOT NULL; allowlisted, no secrets or file contents.

Audit writes for a state-changing operation must be committed in the same database transaction as the metadata state change. Filesystem operations need a staging protocol and compensating cleanup because SQLite and filesystem changes cannot share one atomic transaction.

## 4. Storage layout and path rules

- Root directory is configured by the operator and created with restrictive permissions.
- Tenant directory names are derived from a cryptographic digest of tenant identifiers, not raw tenant names.
- Object filenames are generated by the service from random identifiers; client filenames are metadata only.
- Resolve and validate every server-generated key beneath the configured root.
- Reject absolute paths, parent traversal, NUL bytes, symlinks and non-regular files.
- Use exclusive creation for staging files; never overwrite an existing object key.
- Use no-follow file opening where supported; verify file identity using file descriptors.
- Do not follow symlinks while walking or deleting trees.
- Apply platform-specific permission controls and document unsupported guarantees on Android/Termux or other filesystems.
- Do not expose physical paths in API responses or logs.

## 5. Service contract

All methods receive a server-created authorization context, not a client-supplied tenant argument alone.

### create_upload(context, filename, declared_media_type, stream)
- authorize object:create for the tenant;
- enforce byte limit while streaming, not after buffering;
- write to an exclusive staging key;
- calculate SHA-256 during streaming;
- validate filename length and media type as metadata;
- reject empty or oversized content according to policy;
- fsync where supported;
- transactionally create metadata and audit event as staging;
- promote staging file and mark active; cleanup on failure;
- return object_id, size, digest and state, never storage_key.

### read_object(context, object_id)
- load object by object_id and exact tenant scope;
- authorize read on every request;
- require active state;
- open through safe storage adapter;
- verify regular file and expected size; optionally verify full digest according to integrity policy;
- return a bounded stream and safe content-disposition metadata;
- never disclose whether an object in another tenant exists.

### replace_object(context, object_id, stream, expected_version)
- require replace permission;
- compare-and-swap expected version/hash;
- write new staging object; do not mutate the existing bytes in place;
- atomically switch metadata pointer after verified write;
- retain old object only under retention policy, then securely schedule cleanup;
- audit success or failure.

### delete_object(context, object_id)
- require delete permission;
- transition active to deleting with audit record;
- remove storage bytes using safe adapter;
- mark deleted and retain tombstone metadata according to retention rules;
- retry incomplete deletion safely; never delete a path outside configured root.

### create_export(context, scope)
- validate scope against explicit export schemas;
- query only authorized tenant rows;
- apply field-level redaction and data classification;
- create a short-lived artifact object bound to tenant and requester;
- record export scope, digest, expiry and audit event.

### download_export(context, export_id)
- authenticate and re-authorize tenant membership and requester/role policy;
- require ready state and unexpired token/job;
- require artifact object tenant to equal export tenant;
- deny replay after expiry/revocation;
- audit each download attempt.

### create_backup(context, scope)
- snapshot only the selected tenant or explicitly local scope;
- serialize a versioned manifest;
- encrypt using an approved adapter and externally managed key reference;
- store integrity digest for the encrypted artifact;
- never store raw encryption keys in SQLite, environment logs or repository;
- mark verified only after read-back integrity validation.

### restore_backup(context, backup_id, target)
- authorize restore role;
- verify manifest, format, digest, key availability and tenant binding;
- restore into an isolated staging namespace;
- validate schema, tenant identifiers, record counts and integrity;
- require explicit commit to promote staged data;
- never overwrite live data during validation;
- audit start, validation, commit, rollback and failure.

## 6. API surface (proposed)

- POST /organizations/{organization_id}/storage/objects
- GET /organizations/{organization_id}/storage/objects
- GET /organizations/{organization_id}/storage/objects/{object_id}
- PUT /organizations/{organization_id}/storage/objects/{object_id}
- DELETE /organizations/{organization_id}/storage/objects/{object_id}
- POST /organizations/{organization_id}/storage/exports
- GET /organizations/{organization_id}/storage/exports/{export_id}
- GET /organizations/{organization_id}/storage/exports/{export_id}/download
- POST /organizations/{organization_id}/storage/backups
- GET /organizations/{organization_id}/storage/backups
- POST /organizations/{organization_id}/storage/backups/{backup_id}/restore
- POST /organizations/{organization_id}/storage/restores/{restore_id}/commit
- POST /organizations/{organization_id}/storage/restores/{restore_id}/rollback

API contracts must use request/response schemas with explicit limits, stable error codes, pagination, correlation IDs and idempotency keys for job creation. Do not expose local/unassigned scope through organization routes.

## 7. Authorization matrix

| Operation | Viewer | Member | Admin | Owner |
|---|---:|---:|---:|---:|
| List/read permitted objects | Yes | Yes | Yes | Yes |
| Create/replace own permitted objects | No | Yes | Yes | Yes |
| Delete own permitted objects | No | Yes | Yes | Yes |
| Export tenant data | No | Policy-gated | Yes | Yes |
| Create tenant backup | No | No | Yes | Yes |
| Restore tenant backup | No | No | No | Yes |
| Change retention/legal hold policy | No | No | Policy-gated | Yes |

Object-level grants may narrow this matrix, never widen a role's tenant boundary. Every request re-resolves membership and role; cached authorization must have a bounded lifetime and revocation strategy.

## 8. Failure and recovery protocol

- Upload: staging file without metadata is an orphan candidate; metadata without promoted file remains non-active and is reconciled.
- Replace: old object remains active until new bytes are verified and metadata pointer changes.
- Delete: deleting state is retryable; tombstone remains for audit.
- Export: incomplete artifacts are never downloadable; expired artifacts are revoked before cleanup.
- Backup: only verified manifests can be restored.
- Restore: staging namespace is isolated; failed validation triggers rollback and cleanup.
- Startup reconciliation scans metadata and staging records, not arbitrary filesystem paths; all cleanup is constrained beneath the configured root.

## 9. Security and acceptance tests

Required tests:
1. tenant A cannot list, read, replace, export, restore or delete tenant B objects.
2. missing tenant context is denied.
3. forged tenant_id, actor_id, storage_key and filename path are ignored or rejected.
4. traversal, absolute paths, NULs, symlinks and special files are rejected.
5. oversized and interrupted uploads leave no active partial object.
6. duplicate idempotency key does not create duplicate jobs.
7. concurrent replace uses compare-and-swap and has one winner.
8. export download is denied after expiry, revocation or membership removal.
9. export artifact cannot be reassigned to another tenant.
10. backup tampering and wrong-key restore are rejected.
11. restore cannot change live data before explicit commit.
12. crash recovery reconciles staging files and metadata safely.
13. audit event records actor, tenant, action, result and correlation ID without secrets.
14. legacy local/unassigned records are not visible to organization routes.

## 10. Implementation sequence and gates

Storage-1: schema, migration, repository and safe filesystem adapter.
Storage-2: upload, list, read, replace and delete service.
Storage-3: organization API routes and authorization tests.
Storage-4: export jobs, expiry, revocation and download tests.
Storage-5: encrypted backup adapter and manifest verification.
Storage-6: isolated restore, explicit commit and rollback tests.
Storage-7: offline full-suite verification, static analysis and operational runbook.

A stage is not complete until source code, tests, migration tests, security review and evidence are recorded against an exact commit SHA. No production-ready or compliant claim is permitted before independent review and deployment testing.

## 11. Open engineering decisions

Before implementation, inspect the repository's actual account and organization schema, database connection ownership, migration conventions, API error format, audit store, configuration system and supported filesystem environments. Reuse existing primitives where safe. Do not duplicate identity, audit or tenant authorization logic. Choose upload limits and retention defaults only after product requirements and target-device constraints are confirmed.


## 12. Implementation checkpoint – first slice

Committed components:
- worldcore/storage.py: bounded-bytes local object creation, tenant-scoped listing and reading, exact-tenant deletion, SHA-256 integrity verification, opaque keys, restrictive file creation, symlink rejection and lifecycle audit records.
- worldcore/app.py: authenticated organization object create/list/read/delete routes. Create requires member role, list/read require viewer, delete requires admin or owner.
- tests/test_storage.py: service-level regression cases.
- tests/test_storage_api.py: authenticated API lifecycle, cross-tenant read denial and invalid Base64 rejection.

Not yet implemented: streaming request bodies, object-level ACLs, replace/CAS, durable export jobs, backup encryption, backup manifests, isolated restore and explicit restore promotion. The current Base64 JSON endpoint is bounded by the request schema and service limit, but the framework parses the request body before the service enforces the decoded byte limit; it is not a streaming upload implementation.

Verification status: files were read back from the target branch and route wiring was statically checked. No pytest, ruff, compileall or runtime API test was executed in this work session.


## 13. Implementation checkpoint – streaming and versioned replacement

The initial Base64 JSON upload endpoint has been replaced by a raw request-body streaming upload. The API passes the request's async byte iterator directly to the storage service; the service writes chunks incrementally, enforces the configured byte ceiling during the stream, hashes the bytes while writing, fsyncs the file, and only then transitions the metadata record from staging to active. Failed or oversized streams are marked failed and are not listed or downloadable.

A compare-and-swap replacement operation is also implemented. The caller supplies the previously observed SHA-256 digest using the HTTP If-Match header. New bytes are written to a new opaque object key first; the metadata pointer is changed only if the stored digest still matches the expected version. A stale version is rejected, preventing a lost-update overwrite. The old file is cleaned up after the metadata switch; cleanup failure can leave an orphan for a future reconciliation job.

New API:
- PUT /organizations/{organization_id}/storage/objects/{object_id}
- Requires member role and a valid If-Match SHA-256 digest.
- Uses the same streamed body, filename and media-type headers as create.

New tests cover chunked service uploads, size-limit failure, raw HTTP upload, oversized HTTP body rejection, successful replacement and stale-version rejection.

Remaining gaps: object-level ACLs; robust startup orphan reconciliation; bounded streaming downloads; export jobs; encryption/key provider; backup manifest; isolated restore and explicit promotion. The current service uses synchronous filesystem writes while consuming the async request iterator, so large uploads may block the event loop; production hardening should move disk I/O to an appropriate worker/thread boundary and validate deployment concurrency.

Verification status: GitHub files were fetched back and source-level wiring was checked. No pytest, ruff, compileall or runtime API test was executed.


## 14. Implementation checkpoint – verified streaming downloads

The organization object download endpoint now returns a FastAPI streaming response rather than a fully buffered byte response. The storage service opens the object through a no-follow file descriptor, checks that it is a regular file, verifies the recorded size and performs a complete SHA-256 preflight before yielding response bytes. It then streams bounded chunks from the same descriptor and checks device/inode/size/mtime/ctime identity during transfer. The descriptor is closed when the iterator completes or is closed.

The response includes the stored media type, exact content length, SHA-256 ETag, `X-Content-Type-Options: nosniff`, and a sanitized ASCII filename fallback plus RFC 5987 UTF-8 filename parameter. Tenant scope is resolved before opening the object.

Added regression definitions cover bounded chunk sizes, empty-file reads, cross-tenant denial, tampered content rejection, and API response metadata.

Limitations: the SHA-256 preflight reads the complete file once before sending it, so memory use is bounded but download latency includes a full verification pass. Filesystem metadata checks reduce the risk of mutation during transfer but do not replace immutable storage or OS-level write isolation. A failure detected after response headers have been sent terminates the stream; it cannot reliably be converted into a new HTTP error response. Tests have been committed but have not been executed.


## 15. Implementation checkpoint – tenant object permissions (ACL)

Implemented:
- Additive SQLite table `object_permissions`, keyed by tenant, object, account principal and permission. Supported grants are `read`, `write` and `delete`; duplicate grants are idempotent.
- Object owners retain access to their own objects. Organization administrators and owners can access tenant objects. Other organization members/viewers are denied by default and need an explicit per-object grant.
- Listing returns only objects owned by the account, explicitly readable by it, or visible through its current organization admin/owner role.
- Read/download checks `read`; replacement checks `write`; deletion checks `delete`. ACL checks are made after exact tenant-scoped object lookup.
- Grant/revoke endpoints require current organization admin membership. Grant/revoke operations write storage audit events in the same database transaction.
- Revocation takes effect on the next request; no long-lived ACL cache is used.

API:
- `POST /organizations/{organization_id}/storage/objects/{object_id}/permissions`
- `DELETE /organizations/{organization_id}/storage/objects/{object_id}/permissions`
- JSON fields: `principal_id`, `permission` (`read` | `write` | `delete`).

The object ACL is an additional narrowing layer. It does not grant organization membership, cannot cross tenant boundaries, and cannot elevate a member's organization role. Local unassigned objects remain owner-only.

Remaining review items: add API-level multi-account regression coverage, verify migration behavior against existing databases, and test role changes/revocation during concurrent requests. Source and test definitions are committed; runtime verification has not been performed.


## 16. Source correction – ACL revoke signature

A duplicate `actor_role` parameter was found in `LocalObjectStorage.revoke_permission()`. It caused a Python syntax error in the storage module. The duplicate parameter was removed in commit `78b9997117888e35e2e2460e4380468aaa49da0d` and the corrected source was fetched back from the target branch. This does not establish runtime correctness: compile, unit, API and static-analysis checks remain pending.

Next implementation gate: durable tenant-bound export jobs with per-object ACL revalidation, bounded archive generation, expiry, download-time membership and ACL revalidation, artifact digest verification, and audit events for creation, failure, expiry and every download.
