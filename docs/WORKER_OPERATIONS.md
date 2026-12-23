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

The worker uses SQLite-backed claims and leases, durable bounded retries,
lease heartbeats, cooperative cancellation and metadata-only dead-letter
records. A bounded local worker fleet can be configured with `--workers`,
`--max-attempts`, `--max-running-per-scope`,
`--retry-base-seconds` and `--retry-max-seconds`. The fleet is still
process-local; processes sharing one SQLite database coordinate claims through
its transaction boundary, but this is not a cross-host distributed queue.
Authenticated account and organization APIs expose scoped cancellation and
dead-letter listings. OMEGA worker start/stop controls require a configured
platform operator. Do not expose the API or worker control to an untrusted
network; review [AI Workforce Reliability](AI_WORKFORCE_RELIABILITY.md)
before operating outside a local development environment.
