# Kernel Runtime — read/write serialization hardening

Date: 2026-12-24  
Branch: `kernel/runtime-hardening-20261224`  
Status: **IMPLEMENTATION COMMITTED — TEST EXECUTION AND TARGET INSTALLATION PENDING**

## Scope

The Kernel Runtime owns the in-process lifecycle coordination between module metadata, capability policy, durable storage, event publication, and audit access. Its lifecycle lock serializes operations performed through the Kernel facade. It is not a distributed lock and does not coordinate independent Kernel instances or separate processes.

## Finding and change

The public write and lifecycle methods already used the Runtime's re-entrant lifecycle lock. Three public read methods bypassed it:

- `Kernel.list_events()`
- `Kernel.list_audit()`
- `Kernel.audit_integrity()`

These methods now use the same `_lifecycle_synchronized` wrapper. This prevents a caller using the same Kernel instance from observing an audit/event read interleaved with a facade-level event write. The underlying `KernelStore` continues to provide its own storage lock and SQLite transaction boundaries.

## Regression coverage

`tests/test_kernel_runtime_read_consistency.py` blocks each of the three store reads while another thread attempts a Kernel event write. The write must remain blocked until the read releases the Runtime lifecycle lock. The test then verifies both threads complete and the new event is persisted.

Run focused tests from the repository root:

```bash
python -m pytest -q tests/test_kernel.py tests/test_kernel_runtime_concurrency.py tests/test_kernel_runtime_read_consistency.py
python -m ruff check worldcore/kernel/runtime.py tests/test_kernel.py tests/test_kernel_runtime_concurrency.py tests/test_kernel_runtime_read_consistency.py
```

For the full pre-test assembly and environment requirements, see `docs/kernel-completion/24_KERNEL_PRETEST_ASSEMBLY.md`.

## Installation

Kernel Runtime is part of the existing `globalbrokerai-worldcore` Python distribution, not a separately installable service. On the target device or host, from the repository root:

```bash
python -m pip install -e ".[dev]"
```

Use Python 3.11 or newer as declared by `pyproject.toml`. A clean virtual environment is recommended. This code-level synchronization change does not require Linux namespaces, cgroups, seccomp, network access, cloud services, or GitHub Actions. The complete Kernel and sandbox still require their separately documented platform acceptance tests.

## Acceptance boundary

A GitHub commit confirms only that source and tests were written to the branch. It does not prove that tests passed, Ruff passed, or the package was installed on a target device. Record the exact commit, OS, Python version, environment, commands, exit codes, and test counts when executing validation.

This document does not certify the full Kernel, OS sandbox, production readiness, or commercial licensing.
