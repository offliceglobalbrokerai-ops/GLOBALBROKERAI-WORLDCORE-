# Kernel Completion 04 — Durable Execution, Worker Ownership and Recovery

**Purpose:** guarantee bounded dispatch, durable state transitions, idempotent admission and conservative crash recovery.
**Existing implementation:** `worldcore/kernel/supervisor.py`, `worker_pool.py`, execution tables in `store.py`, `execution.py`; tests in `tests/test_kernel_supervisor.py`, `tests/test_kernel_worker_pool.py` and `tests/test_kernel_store_concurrency.py`.
**Completion status:** implementation is in progress; durable state, idempotency, leases, bounded dispatch, audited cancellation and conservative recovery are implemented, but completion remains gated on the full test matrix and process-restart verification. Distributed scheduling is explicitly out of scope for the Free Core baseline.

## 1. Execution state machine

Canonical states:
- `queued`: accepted and durably recorded, not yet running;
- `running`: worker owns a valid lease;
- `succeeded`: terminal success with validated result;
- `failed`: terminal failure with bounded error code;
- `cancelled`: terminal cancellation under the platform process-control contract;
- `interrupted`: stale/in-flight work found after recovery and not automatically replayed.

Only documented transitions are allowed. A compare-and-set update checks expected prior state and owner/lease token. Terminal rows are immutable except for separately appended diagnostic/audit events.

## 2. Idempotency

Each execution ID is bound to:
- tenant ID;
- module ID and immutable version;
- normalized request fingerprint;
- creation timestamp;
- idempotency key.

Reusing an ID with a different tenant, module, version or request is rejected. Repeating an identical completed request returns the stored terminal record. A queued/running duplicate is reported as already in progress and never dispatched a second time.

This is at-most-once dispatch under the current durable store contract, not exactly-once side effects. External systems may have accepted an action before a worker crash; automatic retry is therefore unsafe without provider-level idempotency and reconciliation.

## 3. Lease ownership

A worker claims an execution with an unpredictable owner token and expiry. Heartbeats renew the lease at an interval shorter than the lease duration. Every state transition verifies owner token and current lease. A worker that loses ownership must stop work and must not commit a result.

Lease expiry is a local database ownership mechanism. It is not consensus, distributed leader election or multi-region coordination. Wall-clock skew and long pauses must be handled conservatively; lease timestamps must be timezone-aware UTC and comparisons validated.

## 4. Worker pool bounds

The in-process pool enforces:
- positive max_workers;
- max_pending greater than or equal to max_workers;
- bounded pending plus running tasks;
- per-tenant pending limit;
- immediate overload rejection;
- closed-state rejection after shutdown;
- cleanup of Future and tenant counters on completion/cancellation.

The pool is a single-process dispatcher. It does not share admission counters between independent processes. A multi-process deployment needs a separate shared queue/ownership design; it must not be implied by SQLite leases alone.

## 5. Recovery protocol

Recovery is opt-in and performed only by a process with exclusive startup ownership of the store:
1. acquire the database-adjacent exclusive recovery lock (non-blocking; refuse concurrent recovery);
2. run SQLite integrity and schema checks;
3. list recoverable records without mutation;
4. evaluate lease expiry and explicit operator cutoff;
5. preserve records with unexpired leases;
6. mark stale queued/running records interrupted using compare-and-set;
7. release only reservations proven to belong to the stale execution;
8. append one recovery audit record per transitioned execution in the same SQLite transaction;
9. expose results for operator review.

Never automatically rerun interrupted work. An operator or workflow must inspect whether an external side effect occurred and issue a new execution ID only when retry is safe.

## 6. Cancellation protocol

Cancellation latches intent in the process supervisor before/during spawn to close the race where cancellation arrives before the child process starts. Queued work transitions with an atomic audit event; running work is persisted as cancelled only after the external supervisor confirms cancellation. Queued Futures can be cancelled before execution; running processes are signalled through the process supervisor. Persist `cancelled` only according to the platform's verified termination semantics. If process termination cannot be verified, keep an explicit uncertain/failed termination record and alert the operator rather than claim success.

## 7. Concurrency and database transactions

SQLite operations that create execution records, claim leases, transition state and recover stale work use immediate transactions and conditional updates. Queue creation, worker claim, terminal completion, queued cancellation and stale recovery append audit records atomically with the state change. Busy timeout and retry behavior must be bounded and observable. Never hold a database write lock while waiting for a plugin process or network request.

The current design supports coordination between store instances sharing the same SQLite database file. It does not support independent database files, distributed regions or arbitrary multi-host workers.

## 8. Observability

Expose bounded, tenant-safe metrics:
- queued/running/completed/failed/cancelled/interrupted counts;
- queue wait and execution duration (aggregate timings from durable `started_at` timestamps);
- lease renewal failures and lost ownership;
- rejected overload by tenant;
- cancellation requested versus confirmed;
- recovery candidate count and outcomes;
- resource reservation leakage;
- sandbox failure and timeout codes.

`ExecutionSupervisor.metrics()` provides aggregate execution counts, active workers, startup recovery totals, lease renewal failures/losses and cancellation request/confirmation totals. `KernelWorkerPool.snapshot()` provides bounded queue counts and aggregate overload/cancellation counters. These snapshots do not expose request payloads or credentials; tenant identifiers are not metric labels.

Do not put request payloads, private content or credentials in metric labels.

## 9. Required tests

- every legal and illegal state transition;
- duplicate same request returns one execution;
- same ID with altered payload/tenant/module is rejected;
- concurrent create/claim/transition from independent store connections;
- expired lease recovery and unexpired lease preservation;
- owner token fencing after lease loss;
- crash at each boundary between queued/running/result persistence;
- no automatic replay of interrupted work;
- cancellation before start, during spawn and during execution;
- per-tenant admission fairness and overload recovery;
- worker shutdown with pending and running tasks;
- stale reservation reconciliation;
- recovery cannot run without exclusive ownership.

## 10. Completion gates

Durable local execution is complete when concurrency, ownership, idempotency, cancellation and recovery tests pass under process restart and concurrent database access. Distributed execution is a later optional layer and must not be required for local Free Core operation.
