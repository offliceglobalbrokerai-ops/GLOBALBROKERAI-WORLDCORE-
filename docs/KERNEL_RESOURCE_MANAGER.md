# Kernel Resource Manager

The local kernel includes an in-memory, thread-safe resource accounting manager.
Operators must assign explicit per-module CPU-unit and memory-MiB budgets before
a module can reserve resources. Reservations are atomic, checked against both
per-module and global budgets, and released by reservation ID.

## Important enforcement boundary

- CPU units are abstract scheduler/accounting units, not OS CPU shares.
- Memory MiB are declared accounting estimates, not measured resident memory.
- This manager does not create processes, impose cgroups/job objects, or isolate code.
- It is not persistent across kernel restarts and must not be used as proof of
  runtime enforcement or production isolation.
- An independently reviewed external sandbox remains mandatory before any
  untrusted module execution is introduced.

The implementation has no third-party dependency and is compatible with the
local-first Free Core.
