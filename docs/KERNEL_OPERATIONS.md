# Kernel operations and safety contract

## Scope

The WORLDCORE kernel is the local-first technical foundation for module metadata,
lifecycle transitions, explicit capability grants, operational configuration,
event persistence, and audit integrity. It is not a business-data store, identity
provider, payment authority, legal decision engine, plugin code executor, or
operating-system sandbox.

## Module lifecycle

- Registration stores declarative metadata only; it never imports or executes module code.
- Module identifiers and dependency identifiers must be valid lowercase identifiers.
- Dependencies must already be registered before a new module is registered.
- A module can be enabled only after all dependencies are enabled.
- An enabled dependency cannot be disabled while an enabled dependent relies on it.
- A module must be disabled and have no dependents before it can be unregistered.
- Startup restoration registers metadata in dependency order, independent of database sort order.
- Missing dependencies, cycles, invalid states, invalid enabled-state ordering, and orphaned grants fail closed.

## Capability policy

- Capabilities are deny-by-default.
- A module must exist, be enabled, and hold an explicit grant before the kernel authorizes a capability.
- Grants are application policy, not proof of OS-level isolation.
- Revocation and module removal are persisted with their audit event in one SQLite transaction.

## Persistence and audit

- SQLite stores metadata, grants, non-secret operational configuration, events, and audit rows.
- The in-memory database mode uses one shared connection for the lifetime of the store; `Kernel.close()` and the context-manager interface release it.
- File-backed databases use WAL journaling, a 10-second busy timeout and FULL synchronous commits. Schema version 1 is tracked with SQLite `user_version`; unknown newer versions fail closed.
- File-backed connections are managed and closed after each operation; the store serializes access with a re-entrant lock.
- Lifecycle state, event journal entry, and hash-chain audit row are committed atomically.
- Event IDs are idempotent; reuse with different content is rejected.
- Integrity verification checks both the hash chain and the one-to-one match between event and audit rows. New writes fail closed when the existing chain is invalid.
- Audit verification currently scans the full local journal on each append; this is intentionally conservative for the current local kernel, but should be replaced by a separately anchored/checkpointed audit design before high-volume production use.
- Kernel startup refuses to load a database whose event/audit history fails integrity verification; orphaned or mismatched plugin manifests also fail closed.
- Event names, actor IDs and event payloads are validated; event payloads must be finite JSON objects no larger than 64 KiB and reject common credential/secret field names.
- A successful local integrity check does not prove protection against an attacker who can rewrite the database and recompute the entire chain. Production deployments need external/remote audit anchoring and protected backups.

## Configuration boundary

Kernel configuration accepts small finite JSON values only. Secret-like keys and common credential-shaped values are rejected. Passwords, access tokens, API keys, private keys, payment credentials, and customer business records belong in dedicated services and secret-management systems, never in kernel configuration.

## Event delivery

The event bus is synchronous and in-process. Each subscriber receives an isolated event copy so one handler cannot mutate the payload seen by another. Kernel lifecycle methods do not report a committed mutation as failed if a subscriber raises; the failure is recorded in the bounded in-memory delivery diagnostics and exposed by health reporting. Direct EventBus.publish calls still propagate handler exceptions. Durable delivery to external workers, retries, dead-letter handling, cross-process delivery, and distributed ordering require a separate durable messaging layer. A successful database commit is not equivalent to successful downstream processing.

## Operational checks

Use `Kernel.health.report()` for a read-only diagnostic snapshot and `Kernel.audit_integrity()`
for event/audit consistency. Create verified, consistent backups with `Kernel.backup_to(path)`;
this uses SQLite's online backup API rather than copying a live database file. Close long-lived
kernels with `Kernel.close()` or a `with Kernel(...)` context manager. Back up the SQLite database using SQLite's backup API or a
consistent filesystem snapshot; do not copy a live database file without accounting for
its journal/WAL state.

## Explicit non-goals

The kernel does not execute plugin or agent code, make legal or financial decisions, own
tenant authorization, authenticate end users, process payments, or claim multi-region
consensus. Those responsibilities remain in their respective domain services.
