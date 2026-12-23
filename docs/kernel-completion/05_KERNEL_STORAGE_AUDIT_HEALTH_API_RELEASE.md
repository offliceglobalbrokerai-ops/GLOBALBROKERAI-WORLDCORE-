# Kernel Completion 05 — Storage, Audit, Health, API and Release Operations

**Purpose:** make the kernel maintainable across upgrades, observable under failure and releasable with reproducible evidence.
**Existing implementation:** `worldcore/kernel/store.py`, `config.py`, `health.py`, `events.py`, `worldcore/schema_migrations.py`, `worldcore/server.py`; tests include kernel store migrations, health, API and security suites.
**Completion status:** local SQLite and hash-linked audit foundations exist; backup/restore drills, production API coverage and deployment evidence remain required.

## 1. Persistence ownership

Kernel storage owns module metadata, grants, non-secret configuration, event records, audit records and durable execution metadata. It must not store plugin source archives, executable payloads, credentials, customer business records or arbitrary application-domain data.

Each table has one owning service and an explicit schema contract. All tenant-owned rows include a tenant identity or an enforceable parent relationship. Every store connection explicitly enables SQLite foreign-key enforcement. Connections use bounded busy timeouts and transactions are kept short. `KernelStore.integrity_check()` includes `PRAGMA foreign_key_check`, so legacy orphaned tenant grants degrade readiness instead of being silently accepted.

## 2. Migration policy

- migrations are monotonically versioned, named and checksummed;
- an applied migration is immutable;
- each migration is transactional and idempotent;
- schema changes are additive or have an explicit reviewed data-preservation plan. The module registry's dependency-constraint column is added with a default empty constraint map so existing module rows remain compatible;
- migration prerequisites are checked before application;
- concurrent startup cannot apply the same migration twice;
- interrupted migration leaves the database in a recoverable state;
- legacy records are preserved and validated after migration.

Every migration adds tests for fresh database, each supported legacy schema, repeated startup, concurrent startup and rollback/recovery where applicable. Do not edit an already released migration definition; add a new version.

## 3. Backup, restore and durability

A release-ready local kernel requires:
- consistent SQLite backup using the online backup API or a coordinated checkpoint;
- encrypted backup option for user-controlled deployments;
- integrity check after backup and before restore;
- documented retention and rotation;
- restore into a clean path without overwriting the only copy;
- post-restore row counts, foreign-key checks, audit-chain verification and health report;
- recovery drill with a recorded duration and result;
- clear behavior when disk is full, read-only or corrupted.

`KernelStore.backup_to()` now creates an exclusive owner-only destination, uses SQLite's online backup API, and verifies SQLite integrity, foreign keys and the complete audit/event projection. `KernelStore.restore_from_backup()` verifies both the source and restored database, writes only to a new owner-only destination, and refuses to overwrite an existing file. These methods provide verified local backup/restore primitives; encryption, retention policy and a timed recovery drill remain release work.

A copied live SQLite file is not automatically a consistent backup. Never silently delete or recreate a corrupt production database.

## 4. Audit journal

Security-relevant operations must record actor, tenant, action, resource, decision, timestamp, correlation ID and bounded metadata. The existing SHA-256 hash-linked journal detects tampering in the recorded chain but is not a digital signature, remote immutability service or protection against an attacker who can rewrite the entire database and recompute hashes.

Required controls:
- canonical serialization and deterministic hashing;
- sequence and previous-hash verification;
- append-only API semantics;
- separate access control for audit read/export;
- redaction of secrets and private payloads;
- periodic integrity verification;
- export/checkpoint to an independently controlled destination for higher assurance;
- alert on a broken chain, missing sequence or unexpected truncation.

Audit writes for state-changing operations should be transactionally coupled to the state change or delivered through a durable outbox. Module capability grant/revoke operations now use the same SQLite transaction for the grant mutation and its hash-linked event, matching tenant grants and module lifecycle operations. Failed audit persistence must not be silently ignored for privileged actions.

## 5. Health and readiness model

Health must report distinct dimensions:
- **core health:** database integrity, migrations, registry consistency and audit chain;
- **security readiness:** identity provider/session, tenant policy and secret boundary;
- **execution readiness:** sandbox configured, OS controls detected and independently attested;
- **operational readiness:** backup age, disk space, queue pressure and worker ownership;
- **integration readiness:** optional provider connectivity and permission state.

Do not make an optional disabled sandbox render the metadata-only kernel unhealthy. Equally, do not report plugin execution as ready merely because a launcher command or environment flag exists. Expose status such as disabled, configured-unverified, operator-reviewed-unverified and independently-verified, with evidence reference and timestamp.

Readiness endpoints are read-only and must not expose paths, secrets, tenant data or detailed vulnerability information to unauthenticated callers.

## 6. API contracts

All kernel APIs must:
- authenticate and authorize before resource lookup;
- derive tenant/principal from trusted session context;
- validate request and response schemas;
- bound pagination, payload size and string lengths;
- use stable error codes;
- support correlation IDs and idempotency for mutations;
- avoid leaking foreign resource existence;
- enforce rate limits on expensive operations;
- expose audit and health data only to authorized roles.

Separate control-plane endpoints (registry, grants, health, execution administration) from data-plane plugin execution. The public API must not provide arbitrary command execution, filesystem access or a raw sandbox launcher interface.

## 7. Events

The current synchronous in-process event bus is local and best-effort. Subscriber exceptions, process crashes and duplicate delivery must be considered. Critical state transitions require durable outbox records and idempotent consumers. Events must carry tenant scope and schema version; sensitive payload content should be minimized.

## 8. Operational runbooks

Required runbooks:
- first start and configuration validation;
- safe upgrade and migration;
- backup and restore;
- corrupted database containment;
- audit-chain failure;
- stuck execution and lost lease;
- worker overload and shutdown;
- module quarantine/suspension;
- sandbox unavailable or security attestation expired;
- disk-full and permission failures;
- incident evidence preservation and recovery.

Each runbook specifies detection, impact, safe containment, commands, expected outputs, rollback and escalation owner. Destructive recovery steps require explicit operator approval and a verified backup.

## 9. Release and verification gates

For each release record:
- exact commit SHA and branch;
- Python/platform versions and hardware profile;
- exact test commands and exit codes;
- test counts and failure list;
- Ruff/lint/type/schema results;
- API and tenant-isolation evidence;
- migration and backup/restore results;
- sandbox attestation and platform limitations;
- dependency/secret scan;
- known exclusions and rollback instructions.

Mandatory suites include kernel unit/API, execution gateway, supervisor, worker pool, store concurrency/migrations, tenant authorization, plugin archive/sandbox, health and full repository regression. Tests must be executed in the target environment; authored tests or static inspection are not execution evidence.

The project constraint remains: no GitHub Actions workflows are required. Verification is local and reproducible. Do not add or enable GitHub Actions as a shortcut.

## 10. Definition of complete kernel

The kernel is complete for local metadata and governance when registry lifecycle, tenant-aware authorization, persistence, audit, migrations, health and management APIs pass their complete suites and backup/restore is proven.

The kernel is complete for third-party execution only when the external sandbox demonstrably enforces OS isolation, resource limits, process-tree containment and network/filesystem policy on every claimed platform.

The kernel is production-ready only when both definitions, operational runbooks, security review and release evidence are satisfied. Do not collapse these three levels into one “100% complete” claim.
