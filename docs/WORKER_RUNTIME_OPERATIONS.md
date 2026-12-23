# Worker Runtime Operations

## Configuration

- `max_concurrency`: maximum number of running tasks allowed for the shared durable queue (default 4).
- `max_running_per_tenant`: maximum simultaneously running tasks for one tenant (default 2).
- `lease_timeout_seconds`: stale worker lease threshold (default 900).
- `handler_timeout_seconds`: coroutine execution deadline (default 300).
- `max_task_attempts`: task retry budget (default 3, maximum 10).
- `retry_base_seconds` and `retry_max_seconds`: bounded exponential retry delay (defaults 2 and 300 seconds).

The global and per-tenant caps are enforced at claim time in the durable SQLite store, not merely by an in-process semaphore. Tenants with fewer active tasks are preferred, then tasks are ordered by creation time and task ID. This is a simple fairness policy, not weighted scheduling.

## Recovery

Workers must heartbeat using their current claim token. The store maintains dedicated indexes for due-task ordering and tenant/state counts; upgrades create these indexes idempotently. Terminal error text is type-checked and capped at 500 characters. Cancellation clears the token; stale recovery clears expired claims and either requeues within the attempt budget or marks the task failed. A stale worker cannot complete a task after its claim has been replaced.

## Monitoring

OMEGA fleet status exposes queue counts, concurrency settings, retry policy and configured handler count. These values describe runtime configuration and observed queue state; they are not a service-level objective or production-readiness certification.

## Safe operation

Use a persistent local database path for restart recovery. Back up the SQLite database using a consistent SQLite backup procedure. Verify restore against a copy before upgrading. Do not share a single SQLite file across hosts or network filesystems; multi-host scheduling requires a transactional database adapter with equivalent claim fencing and quota semantics.

## Release checklist

1. Run the full test suite and lint on every supported Python version.
2. Run migration tests from every schema version shipped to users.
3. Exercise cancellation, retry, lease expiry and duplicate-worker races.
4. Benchmark queue latency, throughput, memory and event-loop responsiveness.
5. Verify backup/restore and process restart recovery.
6. Keep untrusted plugin execution disabled until OS-enforced isolation exists.
