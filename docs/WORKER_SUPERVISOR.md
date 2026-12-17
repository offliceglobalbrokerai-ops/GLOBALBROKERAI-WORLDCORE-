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
repeated startup failures cannot cause an unbounded restart loop. Removing and
re-registering a worker starts a fresh attempt budget.

## Safety boundary

The supervisor does not execute plugin code and does not provide OS-level
sandboxing. A worker process running under the same OS identity may retain
access to the host's resources. Do not treat process supervision as permission
to run untrusted modules.

Before enabling third-party execution, add a reviewed trust model, dedicated
low-privilege identity, container/OS isolation, filesystem and network
allowlists, resource limits, bounded/authenticated IPC, and adversarial tests.
