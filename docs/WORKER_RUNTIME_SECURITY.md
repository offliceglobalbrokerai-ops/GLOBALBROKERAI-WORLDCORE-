# Worker Runtime Security Boundary

## Execution trust model

The worker runtime executes only asynchronous handlers explicitly registered by the host application for a known agent identifier. Agent registry entries and plugin manifests are declarative metadata; registration does not grant executable capability. The runtime does not evaluate arbitrary source, shell commands, serialized callables, or plugin-provided code.

## Enforced controls

- Authenticated API handlers derive owner identity from the account session and organization scope from the organization access service.
- Task reads, lists and cancellation are tenant/owner scoped.
- Durable claim tokens fence stale or cancelled workers from committing late results.
- Lease heartbeat detects loss of ownership and stops the handler coroutine.
- Handler execution has a configurable timeout.
- Task objectives are bounded at 20,000 characters; serialized results are bounded at 1 MiB.
- Global and per-tenant running-task quotas are enforced inside an SQLite immediate transaction, including when multiple fleet instances share the same database.
- Retry attempts are bounded (1–10) and use capped exponential backoff.

## Isolation limitation

An asyncio timeout and coroutine cancellation are not an operating-system sandbox. They cannot reliably stop a handler that blocks the event loop, ignores cancellation, starts unmanaged child processes, or consumes unbounded native memory. Therefore only trusted host-injected handlers may be registered in this runtime. Untrusted third-party plugin code must remain disabled until a separately implemented process/container isolation adapter provides OS-enforced CPU, memory, filesystem, network and syscall restrictions, plus kill-and-reap semantics.

## Required release gate

Do not describe the runtime as production-isolated until adversarial tests prove the isolation adapter, tenant-boundary tests pass, migration/restore tests pass, and the complete test suite runs on supported Python versions.
