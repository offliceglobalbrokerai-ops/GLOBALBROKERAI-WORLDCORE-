# Kernel child clone — Retry and idempotency

**State: PREPARED — NOT STARTED.** Do not launch until explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent workstream: `work/kernel-01-worker-lifecycle-20261223`
- Branch: `work/01-worker-retry-idempotency-20261223`

## Primary assignment
Inspect retries, duplicate submissions, provider idempotency and terminal replay. Implement only existing canonical contracts; test replay and concurrency.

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
Then add crash/restart recovery tests for retry attempts and document at-least-once limits.
This follow-up is handed to the coordinator after acceptance and requires separate authorization.

## Handoff
List inspected/changed files, confirmed defects, fixes, tests and outputs, commit IDs, risks, and COMPLETE/PARTIAL/BLOCKED state.
