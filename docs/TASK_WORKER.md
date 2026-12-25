# WORLDCORE AI Task Worker

Tasks are persisted in SQLite with the states `queued`, `running`, `succeeded`,
and `failed`. `TaskWorker` is an explicit execution component: constructing the
application does not start threads, background jobs, or external services.

A worker atomically claims one queued task using a SQLite write transaction,
routes only to the provider named in the task, and persists the result or a
sanitized exception class. Claims carry a durable lease, a unique fencing token and an incremented attempt
counter. Completion and retry writes must present the current token, preventing an
expired worker from overwriting a newer worker's result. Expired claims are
recovered on the next claim operation; tasks that
exhaust their configured attempt budget become failed with
`WorkerLeaseExpired`. The default budget is three attempts, configurable per
task from one to ten.

Transient `ProviderUnavailable` errors are requeued while attempts remain. The
local polling supervisor picks them up on its next pass. Other exceptions fail
the task immediately. There is no implicit provider fallback.

The worker can be embedded by a local supervisor:

```python
from worldcore.ai.worker import TaskWorker
from worldcore.app import app

worker = TaskWorker(app.state.task_store, app.state.ai_orchestrator)
result = worker.run_once()  # None when the queue is empty
```

Execution is synchronous. Lease recovery protects against abandoned worker
claims, but there is no heartbeat renewal; configure the lease longer than the
provider's maximum request duration. Multi-process claim operations are
serialized by SQLite, but distributed database deployments are not supported.
Cancellation, token streaming, and live Ollama integration tests remain pending.
Authenticated account and organization routes protect task access.
