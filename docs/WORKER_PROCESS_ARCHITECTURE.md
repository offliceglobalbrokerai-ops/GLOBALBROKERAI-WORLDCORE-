# WORLDCORE Worker Process – Initial Architecture

## Scope

The initial WorkerProcess adds a separately spawned Python process and a
private parent/child IPC channel. The control protocol currently supports only:

- health: confirms that the child is responsive;
- shutdown: requests an orderly exit.

The process manager provides request timeouts, process liveness checks, graceful
shutdown, and terminate/kill fallback. Tests cover startup, health, idempotent
startup, validation, and shutdown.

## Explicit non-goals

This implementation does not load plugin archives, import arbitrary modules,
execute user-supplied code, or expose a generic execute RPC. It is not an OS
sandbox and does not make untrusted code safe.

A child process running under the same OS identity may still access files,
network resources, credentials, and other resources available to that identity.
Process separation alone is not a sufficient security boundary.

## Required work before executing third-party modules

1. Threat model and trust classification for modules.
2. Dedicated low-privilege worker identity.
3. Container or OS sandbox policy (namespaces, seccomp/AppArmor, cgroups, or
   equivalent platform controls).
4. Explicit filesystem and network allowlists.
5. CPU, memory, process-count, and execution-time limits.
6. Authenticated/versioned IPC protocol with bounded message sizes.
7. Crash recovery, worker supervision, structured logs, and audit events.
8. Security review and adversarial tests.

Until those controls exist, only trusted host-controlled code may be run, and
the worker remains a control-plane foundation rather than a plugin sandbox.
