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

A Future cannot safely terminate an already-running external process. Running
execution cancellation requires a process identity/control protocol in the
sandbox supervisor and is deliberately not claimed by this pool. Resource
quotas remain accounting controls, not OS enforcement. Production deployments
must configure a separately reviewed OS sandbox and process resource limits.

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
