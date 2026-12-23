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
- `KernelStore` exposes read/query, verified backup, and an atomic event-plus-audit append operation; unaudited public module, grant, plugin-manifest, and config mutation methods are not available. All kernel lifecycle/configuration writes go through the atomic mutation transaction that writes state, event, and audit together.
- `KernelConfigManager` requires an audited mutation callback; it cannot silently fall back to direct unaudited store writes. The low-level SQLite connection helpers remain private implementation details for trusted kernel internals and tests.
- The atomic commit boundary validates operation arity, identifier and state formats, event/action pairing, exact audit payload correspondence, dependency references, plugin permission declarations, and persisted module/removal preconditions before applying a lifecycle write.
- Event IDs are idempotent; reuse with different content is rejected.
- Integrity verification checks both the hash chain and the one-to-one match between event and audit rows. New writes fail closed when the existing chain is invalid.
- Audit verification currently scans the full local journal on each append; this is intentionally conservative for the current local kernel, but should be replaced by a separately anchored/checkpointed audit design before high-volume production use.
- Kernel startup refuses to load a database whose event/audit history fails integrity verification; orphaned or mismatched plugin manifests also fail closed.
- Event names, actor IDs and event payloads are validated; event payloads must be finite JSON objects no larger than 64 KiB and reject common credential/secret field names.
- Direct store event appends enforce the same event contract. Persisted audit verification revalidates event IDs, event names, timezone-aware timestamps, actor IDs, hash encodings and payload shape before accepting the chain.
- Audit verification revalidates persisted payload shape, finite JSON encoding, actor identity and the 64 KiB event bound; malformed, non-object, non-finite or oversized persisted payloads fail closed with a bounded integrity result.
- A successful local integrity check does not prove protection against an attacker who can rewrite the database and recompute the entire chain. Production deployments need external/remote audit anchoring and protected backups.

## Configuration boundary

Kernel configuration accepts small finite JSON values only. Secret-like keys and common credential-shaped values are rejected. Passwords, access tokens, API keys, private keys, payment credentials, and customer business records belong in dedicated services and secret-management systems, never in kernel configuration.

## Event delivery

The event bus is synchronous and in-process. Each subscriber receives an isolated event copy so one handler cannot mutate the payload seen by another. Kernel lifecycle methods do not report a committed mutation as failed if a subscriber raises; the failure is recorded in the bounded in-memory delivery diagnostics and exposed by health reporting. Direct EventBus.publish calls still propagate handler exceptions. Durable delivery to external workers, retries, dead-letter handling, cross-process delivery, and distributed ordering require a separate durable messaging layer. A successful database commit is not equivalent to successful downstream processing.

## Operational checks

Use `Kernel.health.report()` for a read-only diagnostic snapshot and `Kernel.audit_integrity()`
for event/audit consistency. Create verified, consistent backups with `Kernel.backup_to(path)`;
this uses SQLite's online backup API rather than copying a live database file. The API
publishes the completed temporary backup with an atomic no-overwrite hard link, so a path
created concurrently by another process is not replaced; choose a new backup filename for each backup. Close long-lived kernels with `Kernel.close()` or a `with Kernel(...)` context manager.
Do not copy a live database file directly; use the online backup API.

## Explicit non-goals

The kernel does not execute plugin or agent code, make legal or financial decisions, own
tenant authorization, authenticate end users, process payments, or claim multi-region
consensus. Those responsibilities remain in their respective domain services.


## Remaining production gates

The local kernel is not a distributed control plane. Before production or multi-tenant deployment:

1. Run the full Ruff and pytest suite on the supported Python versions and record reproducible results.
2. Perform a threat-model review and independent security review of all callers and direct store access.
3. Add external audit anchoring, protected backup retention and tested restore/recovery procedures.
4. Replace synchronous in-process event delivery with a durable outbox/consumer design where cross-process delivery is required.
5. Define tenant/principal-scoped authorization in domain services; kernel capability grants alone do not provide tenant isolation.
6. Integrate and verify an OS-enforced sandbox before any plugin or agent execution is introduced.
7. Design and test forward migrations for every future schema version; schema version 1 only identifies the current initial schema.
8. Load-test audit append/verification. Full-chain verification on each append is intentionally conservative and scales linearly with journal size.
9. Verify multi-process contention, crash recovery, backup restoration and supported Android/Termux environments.

Do not claim multi-region, eight-billion-user capacity, production readiness, durable external event delivery or plugin execution isolation from this local kernel implementation.
