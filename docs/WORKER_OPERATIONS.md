# Running the WORLDCORE task worker

The worker is opt-in. The API does not spawn it automatically.

Install the project and run one queued task:

```bash
pip install -e ".[dev]"
worldcore-worker --once
```

Run a local polling worker:

```bash
worldcore-worker --database data/worldcore.db --interval 2
```

The default application registers only the local Ollama provider. Start Ollama
separately and explicitly choose `provider="ollama"` when creating a task.
There is no hosted or paid-provider fallback. Stop the worker with Ctrl+C.

## Durable task claims

The SQLite task store uses an atomic claim and a random lease ownership token.
The default lease is 120 seconds. A worker can only complete a task while its
token remains current and unexpired. Expired tasks can be reclaimed; each
claim increments the attempt counter. After three expired claims by default,
the task is marked failed with `LeaseExpiredMaxAttempts`.

Long-running worker implementations must heartbeat their claim before expiry.
The current synchronous `TaskWorker` does not run an independent heartbeat
loop, so its configured lease must exceed the expected provider operation time.
If the lease expires during generation, the worker refuses to overwrite a
newer claim's result.

## Scope and operating boundary

A missing tenant identifier selects only local Free Core tasks
(`tenant_id IS NULL`). It does not expose organization tasks. Organization
workers must use an authenticated tenant scope supplied by the application.

This is a local single-database service, not a distributed queue. SQLite WAL
supports local concurrency but does not provide multi-host coordination,
replication, encrypted backup, or point-in-time recovery. Protect the database
file and its WAL/SHM companions in the local backup procedure.

See [Free Core SQLite Database Foundation](FREE_CORE_DATABASE_FOUNDATION.md)
for schema migration, isolation, recovery, and focused verification details.
