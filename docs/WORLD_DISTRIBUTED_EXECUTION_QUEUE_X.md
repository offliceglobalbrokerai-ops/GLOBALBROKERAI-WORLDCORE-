# WORLD DISTRIBUTED EXECUTION QUEUE X

## Implemented
A SQLite-backed leased queue for JSON task descriptions:
- idempotent enqueue by task ID and payload digest;
- atomic worker claims using `BEGIN IMMEDIATE`;
- expiring leases and owner-token-guarded heartbeat/completion;
- retry limits and delayed retries;
- bounded payload size;
- queue state snapshot.

## Execution model
Workers claim task descriptions and dispatch only task types they explicitly
support. This queue does not load or execute code from task payloads. The
worker's task handler, sandbox launcher, and operating-system enforcement
remain separately trusted components.

## Deployment boundary
SQLite WAL and transactions support cooperating processes on a suitable shared
local filesystem. This implementation is not a multi-region queue and does
not claim safe operation on arbitrary network filesystems. For multi-host or
multi-region deployments, use a dedicated transactional database/queue service,
authenticated worker identities, TLS, and independent infrastructure testing.

## Delivery semantics
Claims are lease-based and therefore at-least-once: a worker may perform work
and crash before recording completion, causing the task to be retried. Task
handlers must be idempotent or use their own deduplication key. Lease tokens
prevent stale workers from overwriting newer queue state; they cannot undo
external side effects already performed by a stale worker.
