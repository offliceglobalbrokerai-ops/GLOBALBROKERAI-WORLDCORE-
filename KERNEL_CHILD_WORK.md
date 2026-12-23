# Kernel child clone — Execution timeout enforcement

**State: PREPARED — NOT STARTED.** Do not launch until explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent workstream: `work/kernel-01-worker-lifecycle-20261223`
- Branch: `work/01-worker-timeouts-20261223`

## Primary assignment
Trace provider timeout propagation and worker cancellation limits. Ensure timeout outcomes cannot be committed by stale claims; do not claim thread cancellation kills provider execution.

## Required procedure
1. Inspect actual source and tests on this branch before editing.
2. Confirm defects with evidence; implement source fixes and focused negative/regression tests.
3. Preserve claim-token fencing, tenant isolation, audit, and fail-closed behavior.
4. Work only on this branch. No merge, rebase, deployment, force-push, or destructive reset.
5. Do not use GitHub Actions. Run tests locally and record exact command and output.
6. Never claim unrun tests passed. Mark absent canonical contracts or unsupported platform controls BLOCKED; do not invent APIs.

## Acceptance
Implementation plus passing focused local tests, documented limitations, exact commit and test report.

## Prepared follow-up (not auto-started)
Then add subprocess timeout tests if supported isolation exists; otherwise document runtime blocker.
This follow-up is handed to the coordinator after acceptance and requires separate authorization.

## Handoff
List inspected/changed files, confirmed defects, fixes, tests and outputs, commit IDs, risks, and COMPLETE/PARTIAL/BLOCKED state.
