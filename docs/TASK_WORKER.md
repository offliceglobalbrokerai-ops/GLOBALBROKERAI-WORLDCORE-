# WORLDCORE AI Task Worker

Tasks are persisted in SQLite with the states `queued`, `running`, `succeeded`,
and `failed`. `TaskWorker` is an explicit execution component: constructing the
application does not start threads, background jobs, or external services.

## Durable claim leases

- A claim records a worker ID, UTC lease expiry, attempt count, and a bounded
  maximum of three claims by default.
- The default lease is 15 minutes. The worker renews it while provider generation
  is in progress; lease renewal is fenced to the current owner.
- A crashed worker's expired lease can be reclaimed by another worker. A worker
  whose lease was replaced cannot persist a late success or failure.
- When the final lease expires, the task becomes `failed` with the sanitized
  error code `LeaseExpiredMaxAttempts`; it is not silently retried forever.
- This is crash recovery for a single SQLite database, not distributed exactly-once
  execution. A provider call may have completed even if the worker crashes before
  saving the result. Provider-side idempotency/reconciliation is still required
  before extending this queue to external side effects.

A worker atomically claims one queued task using a SQLite write transaction,
routes only to the provider named in the task, and persists the result or a
sanitized exception class. There is no implicit provider fallback.

The worker can be embedded by a local supervisor:

```python
from worldcore.ai.worker import TaskWorker
from worldcore.app import app

worker = TaskWorker(app.state.task_store, app.state.ai_orchestrator)
result = worker.run_once()  # None when the queue is empty
```

The worker is synchronous and may run in multiple processes sharing the same
SQLite database, with atomic claims and lease-owner fencing. SQLite remains the
coordination boundary; this is not a multi-host queue service. Automatic retry
of provider exceptions, cancellation, queue administration, and a dedicated
service authentication model are not provided. Keep the API bound to localhost
until authentication and authorization are implemented.
