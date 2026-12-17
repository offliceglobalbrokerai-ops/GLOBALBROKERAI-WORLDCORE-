# WORLDCORE Worker Supervisor

## What it provides

`WorkerSupervisor` manages a bounded collection of worker processes:

- unique worker identifiers and a configurable worker capacity;
- startup health verification;
- health reporting;
- explicit shutdown and shutdown-all operations;
- bounded restart attempts after a worker process exits or becomes unhealthy.

The supervisor is pull-driven. The application host must call
`check_workers()` from its scheduler or service loop. It does not create a
hidden monitoring thread or start background polling automatically.

## Restart policy

Each worker has a configurable maximum number of restart attempts for its
supervisor registration. Attempts are counted before startup is attempted, so
repeated startup failures cannot cause an unbounded restart loop. Failed
restarts use exponential backoff, starting at `initial_restart_delay` and
capped by `max_restart_delay`. The defaults are 1 and 30 seconds. Backoff is
checked using a monotonic clock and never sleeps inside the supervisor; the
host's next call to `check_workers()` determines when a due attempt is made.
The clock is injectable for deterministic tests. Removing and re-registering
a worker starts a fresh attempt budget.

## Safety boundary

The supervisor does not execute plugin code and does not provide OS-level
sandboxing. A worker process running under the same OS identity may retain
access to the host's resources. Do not treat process supervision as permission
to run untrusted modules.

Before enabling third-party execution, add a reviewed trust model, dedicated
low-privilege identity, container/OS isolation, filesystem and network
allowlists, resource limits, bounded/authenticated IPC, and adversarial tests.


## Kernel control-plane integration

The `Kernel` façade can receive a `WorkerSupervisor` instance or create a
local default supervisor. Modules must be enabled and hold explicit
`runtime.start` permission before the kernel will start a worker. Stopping a
worker additionally requires `runtime.stop` and ownership by the requesting
module. Active module workers prevent module disable/unregister operations.

The host can call `kernel.check_workers()` on its own scheduler cadence.
When a restart fails, the supervisor reports `restart_failed`; calls made
before the retry deadline report `restart_backoff`. The remaining delay can
be inspected with `restart_delay_remaining(worker_id)`.
Non-healthy outcomes are written to the kernel event journal as
`kernel.worker.supervision`; worker start, stop, and host-shutdown outcomes
are also audited. `kernel.worker_health()` returns current health snapshots.

Worker ownership is held in memory and is not restored after a kernel restart.
A host must perform orderly shutdown and re-register/reconcile workers during
startup. This integration manages worker process lifecycle only; it does not
load plugin packages or execute third-party module code.
