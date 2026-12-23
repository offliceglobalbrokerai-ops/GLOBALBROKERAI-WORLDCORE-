# Kernel child clone — Database migration test matrix

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-migration-matrix-20261223`

## Primary assignment
Test migrations from representative legacy schemas, foreign keys, orphan rows and interrupted migration states.

## Procedure
Inspect source/tests first. Implement reproducible, deterministic tests and fix only confirmed defects. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run locally and record exact environment, command and output. Separate supported Linux behavior from Android/Termux/PRoot limitations.

## Acceptance
Focused tests pass locally and actual output is recorded; test coverage and platform limits are documented.

## Prepared follow-up (requires separate authorization)
Then add backup/restore compatibility tests across schema versions.

## Handoff
Files inspected/changed; test cases; exact outputs; commit IDs; platform limits; COMPLETE/PARTIAL/BLOCKED.
