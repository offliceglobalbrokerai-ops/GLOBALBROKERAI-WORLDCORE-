# Free Core SQLite Database Foundation

## Scope

This chapter documents the local-first SQLite task persistence foundation implemented
by `worldcore.database.TaskStore`. It is standard-library-only and requires no
hosted database, external AI provider, billing account, or network connection.

The implementation covers:

- durable task rows and additive migration of older task schemas;
- SQLite WAL mode for file-backed databases, configurable busy timeout, and
  foreign-key enforcement on every connection;
- shared in-memory SQLite databases for tests and short-lived local use;
- strict separation between local Free Core rows (`tenant_id IS NULL`) and
  explicitly scoped organization rows;
- atomic task claims using `BEGIN IMMEDIATE`;
- random lease ownership tokens, expiry, heartbeat, and crash recovery;
- bounded retry attempts for expired leases;
- priority-aware queue ordering;
- append-only task lifecycle events;
- bounded input validation and tenant-scoped reads.

## Task lifecycle

A task is created in `queued` state. A worker claims it atomically; the claim
increments `attempt_count`, assigns a random `lease_token`, and sets
`lease_expires_at`. Only the holder of that exact, unexpired token can extend
the lease or complete the task.

If a worker exits or loses connectivity to its local database before completion,
the lease eventually expires. A later worker may reclaim the task. Reclaiming
changes the token, so a delayed worker holding the old token cannot overwrite
the newer worker's result. When the configured attempt budget is exhausted,
the task is marked `failed` with `LeaseExpiredMaxAttempts`.

The default lease is 120 seconds and the default expired-lease attempt budget is
three. Callers can configure these values within the documented validation
bounds. A worker performing long operations must heartbeat before lease expiry;
the synchronous TaskWorker currently finalizes using the lease it acquired and
does not run an independent heartbeat thread.

## Tenant isolation

Every task read, claim, heartbeat, completion, and event-history lookup is
filtered by tenant scope. Omitting `tenant_id` means local Free Core scope and
matches only SQL NULL. It never means "all tenants". Organization callers must
supply their exact non-empty tenant identifier. This repository-level filter is
a defense-in-depth boundary, not a replacement for authenticated API
authorization and organization membership checks.

## Migration and compatibility

Initialization uses additive column migrations and creates indexes and the
event table without deleting existing task rows. Existing task rows receive
`attempt_count = 0`, no lease token, and no expiry. An old running row with no
valid lease is not automatically considered reclaimable until it has an expiry;
operators should review any pre-existing running rows during upgrade.

The public completion method now requires the claim's lease token. Code that
previously called `set_task_state` without a token must pass
`claimed_task["lease_token"]`. The AI TaskWorker has been updated accordingly.

## Storage and recovery boundaries

WAL improves concurrent local reader/writer behavior; it is not a backup.
SQLite files, their `-wal` and `-shm` companions, and the containing storage
volume must be included in a consistent backup procedure. This chapter does
not claim encrypted backups, remote replication, point-in-time recovery, or
multi-host coordination. A single local SQLite database is not a distributed
database.

The event table is an operational history, not a cryptographically tamper-proof
audit ledger. Sensitive prompts, provider credentials, and secrets must not be
copied into event details. The current events record task identifiers, state
transitions, tenant scope, and limited error class information.

## Verification

Focused tests are in `tests/test_database.py`. They cover legacy schema
migration, persistence, token ownership, heartbeat, lease expiry/reclaim,
attempt exhaustion, tenant isolation, priority ordering, event history, and
input validation. Run only the focused test during this stage:

```bash
python -m pytest -q tests/test_database.py
```

This branch update does not run GitHub Actions, create workflows, push to the
main feature branch, or deploy the service. Test results must be recorded only
after the focused command has actually been run in a supported local
environment.
