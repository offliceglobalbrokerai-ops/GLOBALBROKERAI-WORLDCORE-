# WORLDCORE AI Task Worker

Tasks are persisted in SQLite with the states `queued`, `running`, `succeeded`,
and `failed`. `TaskWorker` is an explicit execution component: constructing the
application does not start threads, background jobs, or external services.

A worker atomically claims one queued task using a SQLite write transaction,
routes only to the provider named in the task, and persists the result or a
sanitized exception class. There is no implicit provider fallback. Each claim
has a random lease token, an expiry and an incrementing attempt counter. A
worker can finish a task only while presenting the current lease token; this
fences off a worker that resumes after its lease was reclaimed.

The default provider request timeout is 60 seconds and the default lease is 120
seconds. The lease must exceed the request timeout. When a process dies, another
worker can reclaim the task after expiry. This is at-least-once execution: a
provider call may be repeated if a process dies after the provider completed but
before the result was committed. External side effects must therefore be
idempotent or separately protected. Providers must enforce request timeouts at
their I/O boundary.

The command-line supervisor rejects zero, negative, NaN and infinite polling
intervals and request timeouts. Its default idle polling interval is two
seconds; its default provider request timeout is 60 seconds. Configure these
with `--interval`, `--request-timeout` and `--lease-seconds`. The lease must
be finite, strictly greater than the request timeout and no longer than 30
days. Legacy `running` rows without lease metadata are treated as abandoned
and are eligible for recovery after the lease migration.

The worker can be embedded by a local supervisor:

```python
from worldcore.ai.worker import TaskWorker
from worldcore.app import app

worker = TaskWorker(app.state.task_store, app.state.ai_orchestrator)
result = worker.run_once()  # None when the queue is empty
```

The worker remains synchronous and local-first. Expired claims are recovered
automatically on the next claim attempt; there is no background reaper, lease
heartbeat, distributed scheduler, or cancellation API. Keep the API bound to
localhost until authentication and authorization are implemented.
