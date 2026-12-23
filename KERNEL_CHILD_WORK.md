# Kernel child clone — Kernel concurrency stress tests

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-concurrency-stress-20261223`

## Primary assignment
Exercise concurrent lifecycle mutations, tenant requests, worker claims, heartbeat and recovery. Keep tests deterministic and bounded.

## Procedure
Inspect source/tests first. Implement reproducible, deterministic tests and fix only confirmed defects. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run locally and record exact environment, command and output. Separate supported Linux behavior from Android/Termux/PRoot limitations.

## Acceptance
Focused tests pass locally and actual output is recorded; test coverage and platform limits are documented.

## Prepared follow-up (requires separate authorization)
Then add reproducible stress profile and document supported host/runtime.

## Handoff
Files inspected/changed; test cases; exact outputs; commit IDs; platform limits; COMPLETE/PARTIAL/BLOCKED.
