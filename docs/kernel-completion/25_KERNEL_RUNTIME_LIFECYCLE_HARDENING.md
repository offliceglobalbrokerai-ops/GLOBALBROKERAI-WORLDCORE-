# Kernel Runtime Lifecycle Hardening

Date: 2026-12-24
Branch: `kernel/runtime-hardening-20261224`
Base: `261abb6e112829984ced937a56bca5fe05fc5819`

## Change

The runtime now uses its re-entrant lifecycle lock for tenant capability grant,
revoke and authorization operations, audit event recording, and registry/capability
listing. This prevents a tenant grant and revoke from interleaving across the
persistent write and the in-memory/event-visible lifecycle boundary.

The lock is re-entrant because authorization denial/approval records audit events
through `record_event`, which is itself synchronized.

## Regression coverage

`tests/test_kernel_runtime_concurrency.py` coordinates concurrent grant and
revoke threads with synchronization events. It verifies deterministic final
revocation, no thread errors or hangs, expected audit ordering, and intact audit
hash-chain verification.

## Local verification

From the repository root, using the project's isolated Python environment:

```bash
python -m compileall -q worldcore/kernel
python -m pytest -q tests/test_kernel.py tests/test_kernel_runtime_concurrency.py
ruff check worldcore/kernel/runtime.py tests/test_kernel.py tests/test_kernel_runtime_concurrency.py
```

These commands are instructions, not evidence that they have already run.
No GitHub Actions workflow is required or introduced.

## Installation / deployment

This is a source-level runtime hardening change in the existing Python package;
it does not add a separately installable distribution or a new operating-system
service. To use the change, check out this branch and install the repository
into the target environment using the project's normal editable or wheel
installation process. A target with Python 3.11 or newer and the project's
declared runtime dependencies is required.

Linux namespace, cgroup and seccomp enforcement are not established by this
change. Termux can be used for development and supported metadata/API tests,
but cannot certify production Linux sandbox behavior.

## Status

Implementation and regression test have been committed to this working branch.
Test execution, lint, package build/install, and target-platform acceptance
remain pending until run and recorded against the final commit.
