# Module Registry — implementation and acceptance notes

Status: implementation hardening committed; execution evidence still required.

## Responsibility

`worldcore.kernel.registry.ModuleRegistry` is a metadata-only registry. It records module identifiers, versions, declared dependencies, dependency version constraints, and lifecycle state. It does not import, load, or execute registered module code.

## Implemented behavior

- Canonical bounded module identifiers and bounded printable version metadata.
- Duplicate registration rejection.
- Dependencies must already be registered; self-dependencies and duplicate dependencies are rejected.
- Optional stable semantic-version constraints (`*`, caret, tilde, and comma-separated comparisons).
- Thread-safe registry operations protected by an internal re-entrant lock.
- Dependency-aware enable, disable, unregister, and persisted-state restore operations.
- Enabled dependents prevent disabling or removing their dependencies.
- Module listing is deterministic by module identifier.

## Hardening change

The restore boundary now accepts only actual `ModuleState` enum members. Strings such as `"enabled"`, `None`, and arbitrary objects are rejected before registry state can be mutated. This prevents invalid values from bypassing runtime identity-based lifecycle checks.

Regression coverage is added in `tests/test_kernel_registry_restore.py`. The restore operation also refuses to move a dependency to `REGISTERED` or `DISABLED` while any dependent module remains enabled, matching the normal `disable()` lifecycle guard.

## Installation

The registry is part of the existing `globalbrokerai-worldcore` Python package; it is not a separately installable service. From the repository root, install the package using the project's declared packaging configuration:

```bash
python -m pip install -e ".[dev]"
```

For development and tests, install the project's declared test extras/dependencies as documented in `pyproject.toml`, then run:

```bash
python -m pytest -q tests/test_kernel.py tests/test_kernel_registry_restore.py
python -m ruff check worldcore/kernel/registry.py tests/test_kernel.py tests/test_kernel_registry_restore.py
```

## Acceptance boundary

A GitHub commit is not proof that the tests passed or that the package was installed on a target machine. Record the exact commit, Python version, OS, environment and command output when executing the checks. The registry itself is platform-independent Python metadata logic; no Linux namespaces, cgroups, seccomp, device access, cloud service, or GitHub Actions are required for its unit tests.

This document does not certify the full Kernel, sandbox, packaging lifecycle, or commercial licensing.
