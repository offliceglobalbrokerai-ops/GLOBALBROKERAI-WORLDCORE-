# WORLDCORE SQLite schema migrations

## Purpose

The shared migration runner provides additive, versioned and checksummed schema changes for the local-first SQLite database. It is called by the stores that own the affected tables, so an unavailable table is deferred until its owning store has initialized it.

## Guarantees

- Each migration runs inside an exclusive SQLite transaction.
- Applied versions store a stable name and SHA-256 checksum.
- A checksum/name mismatch fails startup rather than silently reinterpreting an applied migration.
- A migration is recorded only when its prerequisite table exists and the change is applied.
- Repeated startup calls are idempotent.
- Current migrations add task ownership and worker lease metadata, priority
  and fair scheduling indexes, per-scope capacity indexes, durable retry due
  times, cancellation and heartbeat fields, metadata-only dead letters,
  authenticated-session MFA verification state, per-account locale
  preferences and per-account integration consent/one-time action
  confirmations.
- The runner does not delete or reassign legacy records.

## Kernel store schema history

The kernel's own SQLite store records a checksummed baseline in `kernel_schema_migrations`. Existing databases are initialized idempotently before the baseline is recorded. A mismatch in the recorded baseline name or checksum fails startup. The baseline is an integrity marker for the current inline schema; it is not a claim that all historical kernel DDL has been rewritten as replayable version-by-version migrations. New kernel schema changes must use new immutable versions.

See [Kernel database recovery and schema history](KERNEL_STORE_RECOVERY.md) for read-only backup checks and atomic restore behavior.

## Adding a migration

1. Add a monotonically increasing version to `worldcore/schema_migrations.py`.
2. Give it a stable name and immutable definition string.
3. Implement an additive operation that returns false when its prerequisite table does not exist.
4. Add upgrade tests for both the historical schema and repeated execution.
5. Never edit a migration already applied in a released database; add a new version instead.

## Operational boundary

This is an SQLite migration foundation, not yet a full PostgreSQL migration system. Backups, restore drills, interrupted multi-store upgrades, PostgreSQL adapters and production deployment evidence remain separate acceptance requirements.
