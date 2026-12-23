# OMEGA specialist-agent fleet

The 40 specialist entries are role definitions, not 40 autonomous model processes.
Handlers must be explicitly registered by the host; registration does not grant
permissions or start execution.

## Durable task queue

OMEGA stores specialist task metadata in a separate local SQLite database file.
It is not stored in the kernel database or module registry. This keeps task
objectives and results outside kernel ownership alongside business records, legal
data, payment state, and credentials.

The queue supports:
- persistent queued/running/succeeded/failed task states;
- unique claim tokens that fence off stale workers;
- lease renewal while an async handler is running;
- recovery of expired claims at fleet startup;
- bounded concurrent dispatch and per-handler execution timeouts;
- JSON-only persisted results capped at 1 MiB; objectives are capped at 20,000 characters;
- a 10,000-task queued-work limit and per-handler execution timeouts;
- task-content redaction in the OMEGA status summary.

## Host integration

A host application explicitly registers an async handler (synchronous handlers are
rejected) for a known agent ID,
submits work through OMEGA, then asks OMEGA to run queued tasks. No default
external model provider or arbitrary-code execution is implied.

```python
async def handler(task, agent):
    return {"agent_id": agent.agent_id, "task_id": task.task_id}

omega.agent_fleet.register_handler("agent-15", handler)
await omega.submit_agent_task("quality-001", "agent-15", "Run approved checks")
results = await omega.run_agent_tasks()
```

## Current limits

The durable queue is a local single-database component. It does not yet provide
cross-host coordination, tenant-level quotas, durable retry/backoff policies,
distributed scheduling, signed handler packages, or production isolation
certification. The API does not expose a way to upload or register executable
handlers. Those capabilities require separate security and integration work.
