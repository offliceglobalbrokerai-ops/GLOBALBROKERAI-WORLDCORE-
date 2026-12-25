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


## Verified subfunction dispatch

Tasks may optionally carry a canonical `subfunction_id` such as `ORC-0003`.
The identifier is persisted in SQLite and returned in task reads. Existing tasks
without this field retain the original provider-only execution path.

When a task selects a subfunction, the worker dispatches through
`AIOrchestrator.execute_subfunction` before calling the provider. The handler
registry checks the current evidence status at execution time and refuses any
entry that is not `verified`, or any verified entry without an explicitly
registered trusted handler. For the first capability, `ORC-0003` validates and
normalizes the prompt/provider/model tuple before generation. The handler does
not choose a provider or call external systems itself.

The personal task API and organization task creation API accept the optional
canonical `ORC-####` identifier. This is only a selection reference; it does
not grant permissions or mark a catalogue entry verified. The API's existing
account and organization access checks remain in force.


## Durable execution history

Every successful queue claim creates a separate `task_runs` row in the same SQLite
transaction that increments the task attempt counter and assigns its fencing lease.
The row records the run ID, task ID, attempt number, provider, model, selected
subfunction, start time and current status. Completion stores the run's result or
sanitized exception class and end time. A transient provider failure is retained
as `retried` even when the parent task is queued again. If a worker lease expires,
the unfinished run is marked `abandoned` before the task is recovered or failed.

Run history is append-per-attempt and remains available after later retries or
completion. The account API exposes `GET /tasks/{task_id}/runs`; the organization
API exposes `GET /organizations/{organization_id}/tasks/{task_id}/runs`.
Both endpoints verify task visibility before returning history, and the query
reapplies the owner or tenant scope. Lease fencing tokens are never returned.
The result text is retained in the run history as well as the current task record.
