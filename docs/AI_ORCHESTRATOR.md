# AI Orchestrator

The orchestrator routes every generation request to the exact provider named by
the caller. Provider selection is mandatory; there is no default provider,
silent fallback, cloud dependency, or automatic paid-service selection.

## Supported local providers

- Ollama is registered by the standard API application at its local default
  endpoint `http://127.0.0.1:11434`.
- llama.cpp is registered only when the operator explicitly sets
  `WORLDCORE_LLAMACPP_BASE_URL`, for example
  `http://127.0.0.1:8080`. It uses the OpenAI-compatible
  `/v1/chat/completions` endpoint with streaming disabled.
- Requests must still name the provider exactly (`ollama` or `llama.cpp`).
  Merely setting the URL does not select it as a default and no fallback occurs.
- The adapter validates endpoint syntax, finite positive timeouts, response
  shape and a 4 MiB response limit. The configured endpoint is an operator
  trust boundary; do not point it at an untrusted host.

## Execution model

- Synchronous calls use the provider-neutral `AIProvider` contract.
- Optional asynchronous submission uses a local `ThreadPoolExecutor`.
- Admission is bounded by `max_workers + max_queued`; overload raises
  `OrchestratorFull` immediately instead of growing an unbounded queue.
- `submit()` returns a standard `concurrent.futures.Future`.
- Provider and model identity are checked on every response.
- `capacity_snapshot()` exposes counters only, never prompts or output.
- Applications must call `shutdown()` or use the context-manager lifecycle.

The default capacity is one active request and four waiting requests. It is
intentionally conservative for local devices. Increase it only after measuring
memory use and provider limits.

## Cancellation and timeout boundary

A queued Future can be cancelled before it starts. Shutdown can cancel pending
work with `cancel_pending=True`. A running synchronous provider call cannot be
forcibly stopped safely by Python threads; its provider-level timeout and
cooperative I/O cancellation remain responsible for ending that call. The
orchestrator therefore does not claim hard cancellation of an active model
generation.

## Explicitly deferred

Streaming requires a streaming provider protocol and API response contract;
it is not simulated by buffering a completed response. The orchestrator itself does not retry provider calls. Durable task retries
are implemented one layer above it by `TaskWorker`, which classifies provider
availability, timeout and transport failures, applies bounded exponential
backoff and persists retry due times in SQLite. Crash leases, heartbeat
renewal, cancellation requests and dead-letter metadata belong to the
persistent task worker/store, not this in-process scheduler. External
side-effecting providers must still be idempotent because task delivery is
at-least-once. No paid fallback is permitted.

## Validation

Run `pytest -q tests/test_ai_providers.py tests/test_ai_orchestrator.py` and
`ruff check worldcore/ai/providers.py worldcore/ai/orchestrator.py
worldcore/app.py tests/test_ai_providers.py tests/test_ai_orchestrator.py` in
the supported project environment. These commands are local-only; this change
does not enable GitHub Actions.
