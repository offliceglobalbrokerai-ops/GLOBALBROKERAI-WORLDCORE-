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

Startup recovery is opt-in and requires an explicit `recovery_before`
timestamp. For records with a lease, recovery uses the actual lease expiry;
for legacy records without lease metadata, it uses the `updated_at` cutoff.
The read-only `list_recoverable_executions(as_of, older_than=...)` preview
shows the exact candidates and reason before mutation. An unexpired lease is
preserved. Recovery remains an operator-triggered SQLite operation, not a
distributed leader-election protocol; multi-process deployments still need
an external single-owner startup protocol.

The system deliberately does not replay interrupted work automatically: a
process may have performed an external side effect before it crashed. Operators
must inspect the outcome and explicitly submit a new execution ID when retry
is safe. This is conservative at-most-once dispatch, not exactly-once execution.

The supervisor executes requests synchronously and uses a dedicated daemon
heartbeat thread while each request is active. The in-process worker pool may
provide bounded dispatch separately. The external launcher remains responsible
for actual OS isolation and resource enforcement. Tenant identity is mandatory
and passed to the sandbox protocol.

 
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
database file. Owner tokens and expiring leases provide single-database worker
ownership and stale-owner fencing. They are not a consensus protocol, leader
election service, or safe substitute for coordinating recovery across
independent database files or regions.


## Cancellation state and schema migration

Running external executions can be cancelled by execution ID through the worker
pool, execution supervisor, gateway and process supervisor. The process
supervisor records `cancelled` only after the operating system accepts the
termination request. The durable state transition is compare-and-set from
`running` to `cancelled`; quota accounting is released by the gateway's
normal `finally` path.

The SQLite execution table permits `cancelled` as a terminal state. On opening
an existing database whose execution-table CHECK constraint predates this
state, the store performs a transactional table rebuild and copies all
existing execution records before replacing the old table. No existing
execution rows are intentionally discarded by this migration.

Cancellation remains best-effort process control. POSIX process groups are
terminated as a unit. Windows uses Job Objects for the launched process and
inherited descendants, subject to the assignment race documented below. OS
resource limits and full isolation remain the responsibility of the launcher.


Schema inspection and compatibility migration run under an immediate SQLite
write transaction. This serializes startup migration across separate
`KernelStore` instances sharing the same database file, preventing two
processes from simultaneously attempting to rename the legacy execution table.


## Durable execution record invariants

SQLite state transitions validate the data stored with each state. A
successful terminal record must contain a JSON-object result and no error
code. Failed, interrupted and cancelled terminal records must contain a
bounded non-empty error code and no result. Queued and running records cannot
carry terminal result or error data. Invalid combinations are rejected before
the compare-and-set update, preventing contradictory durable records from
being written by direct store callers as well as the supervisor.


## Bounded worker-pool diagnostics

The in-process dispatcher rejects empty execution IDs and IDs longer than
128 characters before reserving queue capacity. Its snapshot reports
point-in-time pending, queued and running Future counts alongside configured
limits. These counters are observational, not a transactional accounting
view: task completion and submission can race with the snapshot, so consumers
must not use the values for admission decisions. Capacity enforcement remains
the bounded semaphore, not the diagnostic counters.


## Cancellation identity race protection

A worker-pool cancellation request retains the Future instance observed at
lookup time. If that Future completes and the execution ID is subsequently
reused, the pool verifies that the same Future is still registered before
forwarding cancellation to the supervisor. This prevents a delayed cancellation
request for an earlier submission from being redirected to a later submission
with the same ID.


## Gateway request identity validation

When a caller supplies an execution ID directly to the gateway, it is validated
as a non-empty string of at most 128 characters before module authorization or
resource reservation. Invalid identifiers therefore cannot consume quota or
enter the external launcher boundary. The ID remains optional for direct
gateway calls that do not use durable worker supervision.


Recovery cutoff comparisons use SQLite `julianday()` rather than lexical
timestamp ordering, so ISO-8601 timestamps with different UTC offsets are
compared as instants. Invalid or unparseable stored timestamps do not satisfy
the stale predicate and are left untouched for operator inspection.


Execution creation timestamps, state-transition timestamps, and recovery
cutoff/update timestamps must be valid timezone-aware ISO-8601 values
(including a UTC offset); a trailing `Z` is accepted. Naive timestamps and
malformed values are rejected before a write transaction starts. Timestamp
validation is applied consistently at the persistence boundary, not only
during startup recovery.


## Durable worker lease primitives

The execution table stores an optional owner token, heartbeat timestamp and lease expiry. Existing databases receive these columns through additive SQLite migrations. The claim operation atomically assigns a queued execution to one owner; competing owners cannot both claim it. The heartbeat operation renews only the matching owner's unexpired lease. Recovery prefers expired leases and uses the legacy timestamp cutoff only for records without lease metadata. These primitives are integrated into the synchronous supervisor: each claimed execution receives a random owner token and a renewable heartbeat lease. See “Supervisor-integrated worker leases” below for lifecycle behavior and remaining deployment limitations.


## Lease-owner guarded terminal transitions

The store exposes `transition_execution_owned` for terminal completion by a
worker that still owns the execution. The update is a single conditional
SQLite write: the execution must still be running, the owner token must match,
and the lease must remain unexpired at the supplied transition timestamp.
Successful completion clears the active owner and lease fields. A stale or
foreign worker cannot commit a result after ownership has changed or expired.
The synchronous `ExecutionSupervisor` is wired to this API: it atomically
claims queued work with an owner token, renews the lease on a heartbeat thread,
and commits success or failure through the owner-guarded transition. The
heartbeat thread is stopped and joined in the supervisor's `finally` path.
If lease ownership is lost, the supervisor refuses a successful terminal
commit and requests best-effort cancellation of the external process.


## Supervisor-integrated worker leases

Each new execution is atomically claimed with a cryptographically random owner
token. The synchronous supervisor starts a daemon heartbeat thread that renews
the lease at a configurable interval (default 15 seconds, with a 60-second
lease). Terminal success/failure/cancellation is committed only through the
owner-guarded store transition while the lease remains valid; terminal commits
clear the owner and expiry fields. If renewal fails, the supervisor marks
ownership as lost, requests best-effort cancellation of the external process,
and refuses to commit a result as successful.

The lease timing values are validated at construction and the heartbeat thread
is stopped and joined on every normal completion path. This is SQLite-backed
single-database coordination, not a consensus protocol or a substitute for
OS-level process isolation. A hard process kill can still prevent graceful
cleanup; expired leases are recovered only through the explicit recovery path.


## Expired-lease recovery and stale-worker fencing

Recovery evaluates leased executions against their actual lease expiry instant,
not merely their creation age. A still-valid lease is preserved even when the
execution itself is older than the operator cutoff. An expired lease is moved
to `interrupted` and its owner and expiry are cleared in the same SQLite
transaction. The former owner can no longer renew the lease or commit a
terminal result through the owner-guarded transition API. Recovery does not
automatically replay the work; retry policy remains an explicit higher-level
decision.


## Read-only recovery preview

`KernelStore.list_recoverable_executions(as_of, older_than=...)` provides
a read-only preview before startup recovery. It returns only queued/running
records that would qualify under the same predicates used by recovery and
labels each candidate as either `expired_lease` or
`legacy_stale_timestamp`. It never changes execution status or ownership.
Operators can inspect candidates before invoking the explicit recovery method.
An unexpired lease and all terminal records are excluded.


## Explicit retry lineage and duplicate prevention

`create_retry_execution(parent_id, retry_id, created_at)` creates a new
queued execution only when the parent is terminal `failed` or
`interrupted`. It copies the parent's tenant, module and request fingerprint,
and records the parent/child relationship in a dedicated SQLite table in the
same immediate transaction. A parent can have at most one explicit retry;
repeating the same parent/child request is idempotent, while a different child
is rejected. Existing execution IDs cannot be repurposed.

Retries are never launched automatically. The caller must explicitly request
the retry and supply a new execution ID; the existing gateway and supervisor
must still perform normal authorization, resource reservation, lease claim and
execution. The durable store retains only the request hash, not the original
payload, so the caller must resubmit the original request and the supervisor's
request-fingerprint check must match. This prevents a retry from silently
changing tenant, module or request content. Cancellation and successful work
are not retryable through this method.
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

Startup recovery is opt-in and requires an explicit `recovery_before`
timestamp. For records with a lease, recovery uses the actual lease expiry;
for legacy records without lease metadata, it uses the `updated_at` cutoff.
The read-only `list_recoverable_executions(as_of, older_than=...)` preview
shows the exact candidates and reason before mutation. An unexpired lease is
preserved. Recovery remains an operator-triggered SQLite operation, not a
distributed leader-election protocol; multi-process deployments still need
an external single-owner startup protocol.

The system deliberately does not replay interrupted work automatically: a
process may have performed an external side effect before it crashed. Operators
must inspect the outcome and explicitly submit a new execution ID when retry
is safe. This is conservative at-most-once dispatch, not exactly-once execution.

The supervisor executes requests synchronously and uses a dedicated daemon
heartbeat thread while each request is active. The in-process worker pool may
provide bounded dispatch separately. The external launcher remains responsible
for actual OS isolation and resource enforcement. Tenant identity is mandatory
and passed to the sandbox protocol.

 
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
database file. Owner tokens and expiring leases provide single-database worker
ownership and stale-owner fencing. They are not a consensus protocol, leader
election service, or safe substitute for coordinating recovery across
independent database files or regions.


## Cancellation state and schema migration

Running external executions can be cancelled by execution ID through the worker
pool, execution supervisor, gateway and process supervisor. The process
supervisor records `cancelled` only after the operating system accepts the
termination request. The durable state transition is compare-and-set from
`running` to `cancelled`; quota accounting is released by the gateway's
normal `finally` path.

The SQLite execution table permits `cancelled` as a terminal state. On opening
an existing database whose execution-table CHECK constraint predates this
state, the store performs a transactional table rebuild and copies all
existing execution records before replacing the old table. No existing
execution rows are intentionally discarded by this migration.

Cancellation remains best-effort process control. POSIX process groups are
terminated as a unit; non-POSIX platforms currently terminate only the direct
child. Windows Job Objects and enforced OS resource limits remain future work.


Schema inspection and compatibility migration run under an immediate SQLite
write transaction. This serializes startup migration across separate
`KernelStore` instances sharing the same database file, preventing two
processes from simultaneously attempting to rename the legacy execution table.


## Durable execution record invariants

SQLite state transitions validate the data stored with each state. A
successful terminal record must contain a JSON-object result and no error
code. Failed, interrupted and cancelled terminal records must contain a
bounded non-empty error code and no result. Queued and running records cannot
carry terminal result or error data. Invalid combinations are rejected before
the compare-and-set update, preventing contradictory durable records from
being written by direct store callers as well as the supervisor.


## Bounded worker-pool diagnostics

The in-process dispatcher rejects empty execution IDs and IDs longer than
128 characters before reserving queue capacity. Its snapshot reports
point-in-time pending, queued and running Future counts alongside configured
limits. These counters are observational, not a transactional accounting
view: task completion and submission can race with the snapshot, so consumers
must not use the values for admission decisions. Capacity enforcement remains
the bounded semaphore, not the diagnostic counters.


## Cancellation identity race protection

A worker-pool cancellation request retains the Future instance observed at
lookup time. If that Future completes and the execution ID is subsequently
reused, the pool verifies that the same Future is still registered before
forwarding cancellation to the supervisor. This prevents a delayed cancellation
request for an earlier submission from being redirected to a later submission
with the same ID.


## Gateway request identity validation

When a caller supplies an execution ID directly to the gateway, it is validated
as a non-empty string of at most 128 characters before module authorization or
resource reservation. Invalid identifiers therefore cannot consume quota or
enter the external launcher boundary. The ID remains optional for direct
gateway calls that do not use durable worker supervision.


Recovery cutoff comparisons use SQLite `julianday()` rather than lexical
timestamp ordering, so ISO-8601 timestamps with different UTC offsets are
compared as instants. Invalid or unparseable stored timestamps do not satisfy
the stale predicate and are left untouched for operator inspection.


Execution creation timestamps, state-transition timestamps, and recovery
cutoff/update timestamps must be valid timezone-aware ISO-8601 values
(including a UTC offset); a trailing `Z` is accepted. Naive timestamps and
malformed values are rejected before a write transaction starts. Timestamp
validation is applied consistently at the persistence boundary, not only
during startup recovery.


## Durable worker lease primitives

The execution table stores an optional owner token, heartbeat timestamp and lease expiry. Existing databases receive these columns through additive SQLite migrations. The claim operation atomically assigns a queued execution to one owner; competing owners cannot both claim it. The heartbeat operation renews only the matching owner's unexpired lease. Recovery prefers expired leases and uses the legacy timestamp cutoff only for records without lease metadata. These primitives are integrated into the synchronous supervisor: each claimed execution receives a random owner token and a renewable heartbeat lease. See “Supervisor-integrated worker leases” below for lifecycle behavior and remaining deployment limitations.


## Lease-owner guarded terminal transitions

The store exposes `transition_execution_owned` for terminal completion by a
worker that still owns the execution. The update is a single conditional
SQLite write: the execution must still be running, the owner token must match,
and the lease must remain unexpired at the supplied transition timestamp.
Successful completion clears the active owner and lease fields. A stale or
foreign worker cannot commit a result after ownership has changed or expired.
The synchronous `ExecutionSupervisor` is wired to this API: it atomically
claims queued work with an owner token, renews the lease on a heartbeat thread,
and commits success or failure through the owner-guarded transition. The
heartbeat thread is stopped and joined in the supervisor's `finally` path.
If lease ownership is lost, the supervisor refuses a successful terminal
commit and requests best-effort cancellation of the external process.


## Supervisor-integrated worker leases

Each new execution is atomically claimed with a cryptographically random owner
token. The synchronous supervisor starts a daemon heartbeat thread that renews
the lease at a configurable interval (default 15 seconds, with a 60-second
lease). Terminal success/failure/cancellation is committed only through the
owner-guarded store transition while the lease remains valid; terminal commits
clear the owner and expiry fields. If renewal fails, the supervisor marks
ownership as lost, requests best-effort cancellation of the external process,
and refuses to commit a result as successful.

The lease timing values are validated at construction and the heartbeat thread
is stopped and joined on every normal completion path. This is SQLite-backed
single-database coordination, not a consensus protocol or a substitute for
OS-level process isolation. A hard process kill can still prevent graceful
cleanup; expired leases are recovered only through the explicit recovery path.


## Expired-lease recovery and stale-worker fencing

Recovery evaluates leased executions against their actual lease expiry instant,
not merely their creation age. A still-valid lease is preserved even when the
execution itself is older than the operator cutoff. An expired lease is moved
to `interrupted` and its owner and expiry are cleared in the same SQLite
transaction. The former owner can no longer renew the lease or commit a
terminal result through the owner-guarded transition API. Recovery does not
automatically replay the work; retry policy remains an explicit higher-level
decision.


## Read-only recovery preview

`KernelStore.list_recoverable_executions(as_of, older_than=...)` provides
a read-only preview before startup recovery. It returns only queued/running
records that would qualify under the same predicates used by recovery and
labels each candidate as either `expired_lease` or
`legacy_stale_timestamp`. It never changes execution status or ownership.
Operators can inspect candidates before invoking the explicit recovery method.
An unexpired lease and all terminal records are excluded.


## Explicit retry lineage and duplicate prevention

`create_retry_execution(parent_id, retry_id, created_at)` creates a new
queued execution only when the parent is terminal `failed` or
`interrupted`. It copies the parent's tenant, module and request fingerprint,
and records the parent/child relationship in a dedicated SQLite table in the
same immediate transaction. A parent can have at most one explicit retry;
repeating the same parent/child request is idempotent, while a different child
is rejected. Existing execution IDs cannot be repurposed.

Retries are never launched automatically. The caller must explicitly request
the retry and supply a new execution ID; the existing gateway and supervisor
must still perform normal authorization, resource reservation, lease claim and
execution. The durable store retains only the request hash, not the original
payload, so the caller must resubmit the original request and the supervisor's
request-fingerprint check must match. This prevents a retry from silently
changing tenant, module or request content. Cancellation and successful work
are not retryable through this method.


## Durable execution dependencies and readiness

The store persists execution dependency edges in
`kernel_execution_dependencies`. A dependency can be added only while the
dependent execution remains queued; both records must exist and belong to the
same tenant. Self-dependencies, cross-tenant edges and cycles are rejected
inside an immediate SQLite transaction. Duplicate edges are idempotent.

`list_ready_executions(limit)` returns queued executions only when every
declared prerequisite has reached `succeeded`. Failed, interrupted,
cancelled, queued or running prerequisites keep the dependent execution
blocked. Results are ordered by creation time and execution ID for stable
inspection. This is a durable readiness query, not yet an automatic
dependency-aware scheduler: callers must explicitly claim ready work through
the existing supervisor, which remains the authority for leases and execution.


## Durable execution priority

Queued executions have a persisted integer priority in the range -100 to 100.
The read-only readiness query sorts eligible work by descending priority,
then by creation timestamp and execution ID for deterministic tie-breaking.
Priority changes are accepted only while an execution is queued. Existing
records migrate additively with priority 0, preserving their previous behavior.

Priority is a dispatch hint, not a reservation or preemption guarantee.
The readiness query applies bounded priority aging to reduce starvation, but
does not implement automatic scheduling or cross-worker fairness; a caller
must still claim work through the lease-protected supervisor. A high-priority
item cannot bypass unsatisfied dependencies or tenant isolation.


## Priority aging and starvation resistance

The read-only list_ready_executions query applies priority aging without
rewriting the persisted operator priority. For every complete
aging_interval_seconds (default 300), a queued and dependency-ready execution
gains one effective priority point, capped at 100. The query accepts an
explicit timezone-aware as_of timestamp for deterministic operation and
testing; when omitted, it uses the current local offset-aware clock.

Aging prevents a continuously waiting low-priority item from remaining below
a fixed high-priority item forever, provided the readiness query continues
to run and dispatch capacity becomes available. It does not reserve capacity,
preempt running work, guarantee tenant-level fairness, or create an automatic
scheduler. Invalid timestamps and non-positive or boolean intervals are
rejected. Persisted priority remains unchanged.


## Identity-safe cgroup cleanup

Linux cgroup cleanup accepts only a direct child of the configured delegated
root whose name matches the WorldCore execution-group digest format. The
manager rejects symbolic links and resolved paths that do not exactly match
the requested group path. This prevents a stale execution ID from redirecting
cleanup into another execution's cgroup through a symlink.

When startup recovery is enabled, the supervisor first commits stale execution
state as `interrupted` under the exclusive store recovery lock. It then asks
the configured cgroup manager to terminate and remove only the deterministic
cgroup for those interrupted execution IDs. If cgroup containment is not
configured, orphan-process cleanup is unavailable and is reported as such;
POSIX process-group signalling alone cannot discover or reliably reap a
process tree after the supervising host process has disappeared.

This recovery path is Linux cgroup v2-specific. Windows Job Objects and
persistent cross-platform process identity recovery are not implemented.


## Windows process-tree termination

On Windows, the plugin process supervisor creates a Job Object with
`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, assigns the launched process to it, and
uses `TerminateJobObject` for cancellation and timeout cleanup. Closing the
job handle also requests termination of remaining members, including
descendants that inherited job membership. If Job Object creation or process
assignment fails, launch is failed closed and the direct launcher process is
terminated best-effort.

This is process-tree lifecycle control, not a complete Windows sandbox:
filesystem, network, token, integrity-level and syscall restrictions remain
the responsibility of the configured trusted launcher and host policy.
The launcher is created with the Windows `CREATE_SUSPENDED` flag. The
supervisor assigns its process handle to the Job Object and resumes the
suspended process through the Windows NT process-resume API only after
assignment succeeds. If assignment or resume fails, startup fails closed and
the suspended launcher is terminated best-effort.
This closes the initial descendant-spawn race for the supervised launcher;
it does not replace the operator's responsibility to prevent the launcher from
explicitly requesting breakaway behavior or otherwise escaping host policy.
