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
