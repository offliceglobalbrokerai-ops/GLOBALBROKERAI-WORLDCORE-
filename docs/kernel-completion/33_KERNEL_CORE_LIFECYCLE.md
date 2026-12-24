# Kernel Core — explicit instance lifecycle

Status: implementation committed; execution evidence is pending.

## Scope

The public `Kernel` façade now has an explicit, idempotent close operation
and supports Python context-manager usage:

- `kernel.close()` marks the façade closed.
- `kernel.is_closed` exposes the lifecycle state.
- `with Kernel(path) as kernel:` closes the façade on normal exit and when
  an exception leaves the context.
- Public methods protected by the lifecycle synchronization decorator reject
  calls after close with `RuntimeError`.
- Entering an already closed instance is rejected.
- If persisted-state restoration fails during construction, the partially
  initialized façade is marked closed before the original exception propagates.

## Resource ownership boundary

`KernelStore` opens short-lived SQLite connections for individual operations;
it does not retain a persistent connection handle. Therefore `Kernel.close()`
does not close a shared database connection or delete database files. It
prevents further use through the public synchronized Kernel façade.

References to internal collaborators (for example `kernel.store`) are not
made safe by this façade lifecycle contract. Consumers must not bypass the
Kernel API and directly operate internal collaborators after close.

## Regression tests

`tests/test_kernel_core_lifecycle.py` covers idempotent close, rejection of
post-close public operations, context-manager cleanup and refusal to re-enter
a closed instance.

Run locally from the repository root:

```bash
python -m pytest -q tests/test_kernel_core_lifecycle.py tests/test_kernel.py
python -m ruff check worldcore/kernel/runtime.py tests/test_kernel_core_lifecycle.py
```

These commands have not been executed as part of this GitHub source update.
No GitHub Actions workflow was triggered.

## Acceptance boundary

This change improves the Kernel façade lifecycle contract. It does not certify
process isolation, sandbox enforcement, tenant isolation, API authentication,
license enforcement, installation, or commercial readiness.
