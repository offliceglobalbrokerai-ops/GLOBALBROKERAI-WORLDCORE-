# Kernel child clone — API authentication matrix

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-api-auth-matrix-20261223`

## Primary assignment
Enumerate kernel, plugin, task and tenant endpoints with auth modes and expected allow/deny results; add tests for uncovered routes.

## Procedure
Inspect actual source and tests first. Implement test or code changes only where grounded in existing contracts. Ensure negative tests prove denial and fault paths. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Do not report unexecuted tests as passed.

## Acceptance
Focused tests pass locally, coverage gaps are documented, and exact commit/test evidence is supplied; otherwise PARTIAL/BLOCKED.

## Prepared follow-up (requires separate authorization)
Then verify matrix coverage against route registration.

## Handoff
Files inspected/changed; invariants covered; test commands/results; commit IDs; uncovered risks; COMPLETE/PARTIAL/BLOCKED.
