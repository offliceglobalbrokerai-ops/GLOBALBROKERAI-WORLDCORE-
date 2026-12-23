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
- Global and per-tenant running-task quotas are enforced inside an SQLite immediate transaction. Multiple fleet instances sharing a database must use identical configured quota values.
- Retry attempts are bounded (1–10) and use capped exponential backoff.

## Existing plugin isolation boundary

WORLDCORE already contains `PluginProcessSupervisor` and `TenantPluginRuntimePolicy`. These provide a fail-closed, operator-configured external launcher for tenant plugins. The OMEGA worker runtime does not bypass that boundary or execute plugin packages directly; a worker that needs plugin functionality must call the tenant policy through an explicitly registered host adapter. The default configuration has no launcher and therefore denies plugin execution.

## Isolation limitation

An asyncio timeout and coroutine cancellation are not an operating-system sandbox. They cannot reliably stop a handler that blocks the event loop, ignores cancellation, starts unmanaged child processes, or consumes unbounded native memory. Therefore only trusted host-injected handlers may be registered in this runtime. Untrusted third-party plugin code must remain disabled unless the existing external launcher is configured and independently verified to enforce OS-level CPU, memory, filesystem, network and syscall restrictions, plus kill-and-reap semantics. The supervisor wrapper alone is not proof that those controls are active.

## Required release gate

Do not describe the runtime as production-isolated until adversarial tests prove the isolation adapter, tenant-boundary tests pass, migration/restore tests pass, and the complete test suite runs on supported Python versions.
