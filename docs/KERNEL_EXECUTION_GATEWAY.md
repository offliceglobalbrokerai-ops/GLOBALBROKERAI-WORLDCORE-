# Kernel Execution Gateway

The execution gateway joins three existing boundaries:

1. Kernel module authorization through `require_capability` (module must be enabled and the exact permission explicitly granted).
2. Explicit per-module CPU-unit and memory-MiB accounting reservations.
3. Delegation to the existing external `PluginProcessSupervisor`.

It never imports or evaluates plugin code inside the API/kernel process. It
rejects execution if the external launcher is absent, validates payloads as
finite JSON, and releases quota reservations on both success and failure.

## Limits

The resource manager remains accounting-only. The process supervisor's
timeout/output limits are not OS sandboxing. The operator-provided launcher
must independently enforce filesystem, network, syscall, identity and actual
CPU/memory/process limits. This gateway is a library boundary and is not yet
exposed as a public plugin invocation API.

## Durable worker supervision and recovery

`ExecutionSupervisor` persists each execution ID, tenant, module, request
fingerprint, state, result metadata and failure code in SQLite. Reusing an
execution ID with different request content is rejected; repeating an
identical completed request returns its stored result rather than running it
again. A request already marked queued or running is not started twice.

On process startup, queued/running records are marked `interrupted`. The
system deliberately does not replay them automatically: a process may have
performed an external side effect before it crashed. Operators must inspect
the outcome and explicitly submit a new execution ID when retry is safe.
This is conservative at-most-once dispatch, not exactly-once execution.

The supervisor is synchronous and does not create background threads or
process pools. The external launcher remains responsible for actual OS
isolation and resource enforcement. Tenant identity is mandatory and passed
to the sandbox protocol.
