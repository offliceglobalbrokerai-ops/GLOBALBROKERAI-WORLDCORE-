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

The worker uses a five-minute claim lease by default. Expired claims are recovered
when a worker next attempts to claim work. Unique fencing tokens prevent a stale
worker from committing after its lease has been replaced. Each task allows three
attempts by
default (one to ten may be selected by the internal TaskStore API). Temporary
provider-unavailable errors are requeued until the attempt budget is exhausted;
other execution errors fail immediately. Keep the lease longer than the configured
provider request timeout because lease heartbeats are not implemented.

Task API routes require an authenticated account or authorized organization
membership. The worker itself is a local process and should only be operated by a
trusted local user. Distributed database deployments, cancellation, streaming and
production process supervision remain pending.
