# Running the WORLDCORE task worker

The worker is opt-in. The API does not spawn it automatically. On startup it requeues
abandoned running tasks whose lease is older than the configured threshold (15
minutes by default). Each claim receives a fencing token, and the worker renews its lease while a
provider call is running. A worker whose lease was recovered cannot overwrite
the result of the newer claim.

Install the project and run one queued task:

```bash
pip install -e ".[dev]"
worldcore-worker --once
```

Run a local polling worker:

```bash
worldcore-worker --database data/worldcore.db --interval 2 --lease-timeout-seconds 900
```

The default application registers only the local Ollama provider. Start Ollama
separately and explicitly choose `provider="ollama"` when creating a task.
There is no hosted or paid-provider fallback. Stop the worker with Ctrl+C.

The worker remains a local opt-in service. Configure API authentication before
binding the API beyond loopback. Lease recovery is performed at worker startup and active workers renew their lease
approximately every third of the configured timeout. Per-tenant worker quotas,
durable retry policy, backoff, and multi-worker operational monitoring remain
unfinished.
