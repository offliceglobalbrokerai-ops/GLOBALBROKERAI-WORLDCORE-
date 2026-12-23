# Kernel child clone — Security invariant test suite

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-security-invariants-20261223`

## Primary assignment
Map kernel security invariants to executable tests; cover identity, tenant, capability, audit, revocation and sandbox fail-closed paths.

## Procedure
Inspect actual source and tests first. Implement test or code changes only where grounded in existing contracts. Ensure negative tests prove denial and fault paths. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Do not report unexecuted tests as passed.

## Acceptance
Focused tests pass locally, coverage gaps are documented, and exact commit/test evidence is supplied; otherwise PARTIAL/BLOCKED.

## Prepared follow-up (requires separate authorization)
Then add mutation tests proving each invariant test fails when the control is deliberately bypassed in a test fixture.

## Handoff
Files inspected/changed; invariants covered; test commands/results; commit IDs; uncovered risks; COMPLETE/PARTIAL/BLOCKED.


## Coordinator implementation update — PARTIAL
Inspected `run_kernel_tests.sh` and enumerated the actual `tests/` directory on this branch. Found a concrete runner defect: it referenced nonexistent `tests/test_tenant_access.py`, which would make the focused pytest invocation fail during collection. Replaced that missing path with existing security coverage: `tests/test_ai_runtime_authorization.py`, `tests/test_server_security.py`, `tests/test_tenant_isolation.py`, and `tests/test_tenant_plugin_runtime_policy.py`. Re-fetched the directory and runner and verified every focused test path exists. Commit: `9947107d93b2d8cd2c314b08403c17447b6fbb5f`. Tests were NOT executed. Run `bash run_kernel_tests.sh` locally to verify; no GitHub Actions used. State remains PARTIAL until actual compile, focused and full pytest outcomes are recorded.


## Coordinator implementation update — PARTIAL
Further review found `tests/test_task_api.py` still used unauthenticated requests although `worldcore/app.py` now requires `WORLDCORE_API_TOKEN` for `/tasks`; those tests would receive 503/401 instead of exercising the endpoint. Added an autouse test fixture that sets a test admin token and a TestClient with the matching bearer header. Added `tests/test_task_api.py` to the focused runner. Re-enumerated the branch's `tests/` directory and verified every focused runner path exists. Commits: `d35a521c4c942139de290e76ca737597bcc38a3d`, `6fa028e1b77104950842842e2a26eb000b400091`. No tests were executed. Run `bash run_kernel_tests.sh` locally; completion remains PARTIAL until compile, focused tests and full suite pass.
