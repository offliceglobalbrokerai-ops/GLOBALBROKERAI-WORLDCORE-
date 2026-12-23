# WORLDCORE AI Task Worker

Tasks are persisted in SQLite with the states `queued`, `running`, `succeeded`,
and `failed`. New task admission is capped at 100 pending tasks per personal
account or organization by default. Pending means `queued` or `running`;
terminal tasks do not consume quota. The quota check and insert share an
immediate SQLite write transaction, preventing concurrent requests from
bypassing the limit. The HTTP API returns 429 when the scope reaches its quota.
Direct callers can configure `max_pending_per_scope` (1-10000). `TaskWorker`
is an explicit execution component: constructing the application does not
start threads, background jobs, or external services.

A worker atomically claims one queued task using a SQLite write transaction,
routes only to the provider named in the task, and persists the result or a
sanitized exception class. There is no implicit provider fallback. Each claim
has a random lease token, an expiry and an incrementing attempt counter. A
worker can finish a task only while presenting the current lease token; this
fences off a worker that resumes after its lease was reclaimed.

Tasks accept an integer priority from -1000 through 1000; higher values are
claimed first, with FIFO ordering within the same priority. The queue is
indexed for priority ordering and expired-lease scans.

The default provider request timeout is 60 seconds and the default lease is 120
seconds. Expired claims are bounded by a default maximum of three attempts
(configurable from 1 through 100). When a running task's lease expires after
its final allowed claim, the next claim transaction marks it failed with the
sanitized error code `LeaseExpiredMaxAttempts`, clears its lease, and does not
reclaim it. The same attempt budget governs transient provider retries. The worker retries
only provider availability, timeout and transport failures; invalid provider
selection and request validation failures are terminal. Retry delays use
bounded exponential backoff, defaulting to two seconds initially and 300
seconds maximum. The schedule is persisted in `next_attempt_at`, so process
restarts do not reset it. When the budget is exhausted, the task is failed and
a metadata-only dead-letter record is stored. The lease must exceed the request
timeout. When a process dies, another
worker can reclaim the task after expiry. This is at-least-once execution: a
provider call may be repeated if a process dies after the provider completed but
before the result was committed. External side effects must therefore be
idempotent or separately protected. Providers must enforce request timeouts at
their I/O boundary.

The command-line supervisor rejects zero, negative, NaN and infinite polling
intervals and request timeouts. Its default idle polling interval is two
seconds; its default provider request timeout is 60 seconds. Configure these
with `--interval`, `--request-timeout`, `--lease-seconds` and
`--max-attempts`. The lease must
be finite, strictly greater than the request timeout and no longer than 30
days. Legacy `running` rows without lease metadata are treated as abandoned
and are eligible for recovery after the lease migration.

For continuous local processing, `worldcore-worker` uses an explicit
`TaskWorkerSupervisor`. Configure a bounded thread count with `--workers`
(1-64); the default is one. Configure the maximum number of simultaneously
active claims per account or organization with `--max-running-per-scope`
(1-64); the default is two. Threads share the SQLite atomic claim boundary,
so a task is claimed by only one current lease owner. Construction does not
start threads: the supervisor requires an explicit `start()` call and
`stop()` requests shutdown and joins its threads. Its snapshot reports
processed, succeeded, failed, retried, cancelled, dead-lettered, idle-poll
and worker-error counts without exposing prompts or generated content. Worker exceptions are counted by class
only. The supervisor retains a lifetime error total but clears its consecutive
error count after the next successful poll, allowing OMEGA to recover from a
transient provider/runtime failure. A claimed task whose execution cannot be
durably finalized is left for lease recovery.

The supervisor is process-local. Multiple processes sharing the same SQLite
database also share its durable round-robin cursor and atomic claim boundary,
but each process must be configured with appropriate local resource limits.
There is no cross-host distributed scheduler or remote control plane.

The worker can be embedded by a local supervisor:

```python
from worldcore.ai.worker import TaskWorker
from worldcore.app import app

worker = TaskWorker(app.state.task_store, app.state.ai_orchestrator)
result = worker.run_once()  # None when the queue is empty
```

The worker remains synchronous and local-first. The CLI starts a bounded
supervisor for continuous processing; `--once` still processes at most one
task and does not start worker threads. Expired claims are recovered
automatically on the next claim attempt. Active workers renew leases with a
fenced heartbeat while provider calls are running. Cancellation immediately
terminates queued tasks and marks active tasks for cooperative cancellation;
an in-flight synchronous provider call cannot be forcibly interrupted and is
finalized as cancelled when it returns. There is no background reaper or
cross-host distributed scheduler. Keep the API bound to localhost until
authentication and authorization are implemented.


OMEGA is the explicit application-level lifecycle authority for the local
worker fleet. Its status and lifecycle endpoints are documented in
`docs/OMEGA_CONTROL_PLANE.md`. Constructing the application creates an inert
OMEGA controller; workers start only after an explicit
`POST /omega/workers/start`. Shutdown stops the worker fleet before an
application-owned orchestrator is closed.


Schema migration 9 adds durable retry due times, cancellation requests,
heartbeat timestamps, a due-retry index and a dead-letter metadata table.

The queue uses schema migration 7 for durable round-robin scheduling between
personal accounts and organizations. Migration 8 adds an expression index for
scope/status/lease lookups used by the per-scope concurrency gate. The
scheduler chooses the next eligible
scope after the previously served scope, wrapping at the end, then selects the
highest-priority task within that scope with FIFO tie-breaking. The cursor and
lease claim are committed in the same SQLite write transaction. Expired leases
do not count against the per-scope running limit. Direct task execution also
enforces the scope limit. Tasks with neither owner nor tenant are in the global
unowned scope and do not consume an account concurrency allowance.

OMEGA exposes this policy in `GET /omega/status`. All OMEGA status and control
routes require a valid account session and a user ID explicitly listed in
`WORLDCORE_OMEGA_ADMINS` (comma-separated). An organization administrator is
not automatically a platform OMEGA operator. The operator must also satisfy
the existing MFA policy where applicable.
