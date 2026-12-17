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

This initial worker is a local single-process service. Do not expose the API or
worker control to an untrusted network; authentication, authorization, crash
leases and multi-worker operations are still pending.
