# WORLDCORE AI Task Worker

Tasks are persisted in SQLite with the states `queued`, `running`, `succeeded`,
and `failed`. `TaskWorker` is an explicit execution component: constructing the
application does not start threads, background jobs, or external services.

A worker atomically claims one queued task using a SQLite write transaction,
routes only to the provider named in the task, and persists the result or a
sanitized exception class. There is no implicit provider fallback. The worker
accepts an explicit finite positive `request_timeout` (60 seconds by default)
and passes it to the provider for each generation; providers must enforce that
timeout at their I/O boundary.

The command-line supervisor rejects zero, negative, NaN and infinite polling
intervals and request timeouts. Its default idle polling interval is two
seconds; its default provider request timeout is 60 seconds. Configure these
independently with `--interval` and `--request-timeout`.

The worker can be embedded by a local supervisor:

```python
from worldcore.ai.worker import TaskWorker
from worldcore.app import app

worker = TaskWorker(app.state.task_store, app.state.ai_orchestrator)
result = worker.run_once()  # None when the queue is empty
```

This first worker is synchronous and single-process safe at the claim boundary.
It does not yet provide automatic retries, leases for crash recovery, distributed
workers, cancellation, or authentication. Keep the API bound to localhost until
authentication and authorization are implemented.
