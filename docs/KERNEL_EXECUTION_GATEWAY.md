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

 
## Recovery ownership

Creating another supervisor instance does not automatically interrupt work
owned by a live worker. Startup recovery is opt-in through
`ExecutionSupervisor(..., recover_on_startup=True)` and must be invoked only
by the process that has exclusive startup ownership of the store. This is not
a distributed lease or leader election; multi-process deployments still need
an external single-owner startup protocol before enabling recovery.

## SQLite concurrency guarantees

Execution creation uses an immediate SQLite write transaction so competing
store instances serialize idempotency checks and inserts. State transitions
also use an immediate transaction and a conditional status update, providing
compare-and-set behavior across separate store instances sharing the same
SQLite database. Startup recovery is serialized with these state transitions.
Connections configure a 10-second SQLite busy timeout.

These guarantees apply to SQLite transaction coordination on the shared
database file. They do not provide distributed worker ownership, leases,
leader election, or safe automatic recovery while another process is alive.
