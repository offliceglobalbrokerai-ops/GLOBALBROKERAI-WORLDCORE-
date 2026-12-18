# Kernel Worker Pool

The `KernelWorkerPool` provides bounded concurrent dispatch around the durable
`ExecutionSupervisor`. It uses Python's standard-library thread pool; plugin
code is still delegated through the gateway to the configured external
sandbox launcher and is never imported or executed by the dispatcher.

## Capacity and overload

- `max_workers` controls concurrent supervisor calls.
- `max_pending` caps the total running plus queued submissions.
- A full pool raises `WorkerPoolFull` immediately instead of accepting an
  unbounded queue.
- Shutdown rejects new submissions. Optional pending cancellation affects only
  tasks that have not started.

## Cancellation and safety boundary

A Future cannot safely terminate an already-running external process by
itself. The pool therefore delegates running-task cancellation through the
execution-ID process-control protocol described below. Resource quotas remain
accounting controls, not OS enforcement. Production deployments must configure
a separately reviewed OS sandbox and process resource limits.

## Usage

```python
pool = KernelWorkerPool(execution_supervisor, max_workers=4, max_pending=16)
future = pool.submit("execution-123", execution_request)
result = future.result()
pool.shutdown(wait=True, cancel_pending=True)
```

This pool is a single-process dispatcher, not a distributed queue or multi-host
scheduler. Durable execution state remains in SQLite; deployments with
multiple processes need an external queue/ownership protocol.


## Execution cancellation

The pool exposes `cancel(execution_id)`. It first attempts to cancel a Future
that has not started. For a running task it delegates to
`ExecutionSupervisor.cancel`, the gateway and the external process supervisor.
The sandbox supervisor terminates the registered process group on POSIX (or the
immediate child on other platforms) and the durable execution record becomes
`cancelled`. This is a best-effort process-control channel, not a guarantee
that arbitrary descendants can be controlled on every operating system.


## Per-tenant admission fairness

The per-tenant pending limit caps queued plus running submissions owned by
one tenant. It defaults to the global max_pending value; operators can choose
a lower value to prevent one tenant from occupying every slot. Requests must
carry a canonical non-empty tenant_id, used as the admission identity.
Leading or trailing whitespace is rejected rather than silently treated as a
distinct tenant identity. Execution IDs follow the same canonical whitespace
rule. Capacity is
released when the Future finishes or is cancelled. A tenant at its limit
receives WorkerPoolFull, while other tenants may still use remaining capacity.

This is single-process admission control, not a distributed quota: multiple
worker-pool instances do not share counters. It does not guarantee equal CPU
time or completion latency, and it does not replace durable authorization or
tenant checks in the execution gateway.
