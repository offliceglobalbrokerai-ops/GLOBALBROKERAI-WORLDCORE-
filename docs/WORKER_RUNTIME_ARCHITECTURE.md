# WORLDCORE Worker Runtime Architecture

## Components

- **OMEGA control plane**: supervisory API used by trusted application services.
- **AgentFleet**: validates agent IDs, accepts explicitly injected async handlers, enforces execution deadlines and manages worker loops.
- **AgentTaskStore**: existing durable SQLite queue; the single source of truth for task ownership, claims, leases, retries, cancellation and terminal state.
- **Host handler adapters**: trusted application-provided implementations. Agent metadata alone never executes code.

## Scheduling and concurrency

AgentFleet starts a bounded number of worker loops. Every task claim is serialized by SQLite `BEGIN IMMEDIATE`. Before claiming, the store checks the global running-task cap and selects a due queued task whose tenant has capacity. Tenants with fewer running tasks are preferred; ties are broken by creation time and task ID. This is tenant-aware best-effort fairness, not weighted or strict round-robin scheduling.

## Lifecycle and fencing

Claims receive unique tokens. Heartbeats renew only the current token. Completion, failure and cancellation are conditional on current task state and claim token. Cancellation clears the token; late completion from the old worker is rejected. Failed attempts are requeued with bounded exponential backoff until the attempt budget is exhausted.

## Persistence

Task rows and ownership metadata live in the existing OMEGA agent database. Schema migration is additive where possible and rebuilds the legacy state constraint when adding the cancelled state. A persistent local SQLite database supports process restart recovery. Multi-host operation over shared network filesystems is not supported.

## Trust boundary

The runtime is an async task dispatcher, not a general-purpose sandbox. Untrusted plugin code must not be registered as a handler. OS-level isolation requires a separate process/container execution adapter and is not certified by this implementation.
