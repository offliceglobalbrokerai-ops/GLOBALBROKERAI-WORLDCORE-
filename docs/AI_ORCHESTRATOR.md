# AI Orchestrator

The orchestrator routes every generation request to the exact provider named by
the caller. Provider selection is mandatory; there is no default provider,
silent fallback, cloud dependency, or automatic paid-service selection.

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
it is not simulated by buffering a completed response. Automatic retries
require provider-specific transient-error classification and idempotency rules;
therefore this version does not retry failed generations. Crash leases and
durable task recovery belong to the persistent task worker/store, not this
in-process scheduler. No paid fallback is permitted.

## Validation

Run `pytest -q tests/test_ai_orchestrator.py` and `ruff check
worldcore/ai/orchestrator.py tests/test_ai_orchestrator.py` in the supported
project environment.
