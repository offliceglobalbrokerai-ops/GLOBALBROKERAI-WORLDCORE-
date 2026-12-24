# Kernel Pre-Test Assembly Gate

Date: 2026-12-24  
Branch: `feature/asia-world-core-x`  
Purpose: prepare a reproducible local environment and evidence bundle before final acceptance testing.  
Status: **ASSEMBLY IN PROGRESS — NOT A TEST PASS OR RELEASE CERTIFICATION**

## Scope

This gate covers the kernel and its security-critical boundaries:

- Kernel lifecycle, module registry, capabilities, tenant grants and policy.
- Durable execution records, migrations, audit journal, backup and recovery.
- Worker pool, supervisor, priority ordering, cancellation and concurrency.
- Resource accounting, cgroups, Linux namespaces, seccomp and sandbox launcher.
- Plugin package trust, archive validation and fail-closed execution policy.
- API authorization, tenant isolation and readiness reporting.

## Isolated test environment

Run from the repository root:

```bash
bash scripts/prepare_kernel_pretest.sh
```

The script creates `.venv-kernel-pretest` without inheriting system site-packages, installs the dependencies declared by `pyproject.toml`, prints interpreter and dependency provenance, compiles source, runs the focused kernel/security suites, runs Ruff on the kernel/security boundary, and finally runs the complete pytest suite.

If the environment already exists but is invalid, the script stops rather than deleting or silently reusing it. Inspect the environment and choose a new path with `WORLDCORE_PRETEST_VENV`.

## Deterministic test rule

Tests that assert queue ordering must supply a fixed timezone-aware `as_of` value. They must not depend on the machine's current date. Priority aging remains separately tested with explicit timestamps and an explicit aging interval.

## Platform boundary

Termux is suitable for local development and metadata/API tests where the individual test supports that platform. It is not evidence of production Linux sandbox parity. Plugin execution remains fail-closed unless the required Linux isolation controls are present and independently verified.

Final sandbox acceptance must be performed on each claimed Linux target and must include process-tree containment, filesystem and network isolation, CPU/memory enforcement, output bounds, cancellation races, descendant termination and crash recovery.

## Evidence required for each run

Record:

- Full commit SHA and branch.
- Device/OS/kernel and Python version.
- Virtual-environment path and proof that system site-packages are not inherited.
- FastAPI, Pydantic, HTTPX, pytest and Ruff versions and import paths.
- Exact command, exit code, passed/failed/skipped counts and retained output.
- Any platform-specific skips and the reason for each skip.

A skipped test is not a pass. A green unit-test suite is not a security certification.

## Remaining release gates

- Complete test suite and lint on a frozen commit.
- Clean package build/install and supported-platform matrix.
- Adversarial tenant/auth/revocation and audit-failure tests.
- Linux sandbox integration tests on supported hosts.
- Backup/restore, migration and corruption/failure drills.
- Frontend production build and local browser smoke test.
- Dependency/license inventory and SBOM.
- Separate legal review of code license, commercial entitlements, third-party rights and contract terms.

No GitHub Actions are used or required. Preserve the approved first-run UI unchanged; this gate does not authorize visual changes.
