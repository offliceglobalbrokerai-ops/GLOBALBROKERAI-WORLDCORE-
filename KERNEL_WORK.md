# Kernel workstream 08 — Integration and verification

## Scope
Cross-cutting integration, kernel status/health truthfulness, configuration actor attribution, regression matrix, local test harness and evidence-based release gate.

## Required audit
Inspect `worldcore/kernel/runtime.py`, `worldcore/kernel/config.py`, `worldcore/app.py`, `run_kernel_tests.sh`, `pyproject.toml` and all relevant tests. Verify config mutation callbacks and actor IDs are consistent, status reflects health, startup/recovery fail safely and test scripts include every new suite.

## Acceptance
Run syntax/compile checks, focused Kernel/OMEGA/sandbox/worker tests and full repository suite on a supported local environment. Record exact command, Python version, counts, failures and unsupported-platform limitations. Build a cross-workstream integration checklist and reject conflicting assumptions.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. A draft PR or passing focused tests is not proof the entire Kernel is complete.

## Prepared next stage — after primary work is accepted
After test substreams are accepted, run the consolidated local Kernel suite, classify every failure, verify release gates and produce a single evidence-backed completion report. Do not use GitHub Actions.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator progress update
Security-invariant test child: PARTIAL — repaired a nonexistent test path in the focused runner, added existing tenant/API security tests, and aligned task API tests with mandatory admin-token auth. Directory check confirms every focused path exists. Tests not run; local compile/focused/full suite still required.
