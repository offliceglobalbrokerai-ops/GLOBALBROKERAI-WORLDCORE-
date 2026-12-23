# Kernel child clone — Platform compatibility tests

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-platform-compatibility-20261223`

## Primary assignment
Check imports, dependencies and supported behavior across standard Linux, Android/Termux and PRoot; separate unsupported OS sandbox features.

## Procedure
Inspect source/tests first. Implement reproducible, deterministic tests and fix only confirmed defects. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run locally and record exact environment, command and output. Separate supported Linux behavior from Android/Termux/PRoot limitations.

## Acceptance
Focused tests pass locally and actual output is recorded; test coverage and platform limits are documented.

## Prepared follow-up (requires separate authorization)
Then maintain a verified compatibility matrix with actual run evidence.

## Handoff
Files inspected/changed; test cases; exact outputs; commit IDs; platform limits; COMPLETE/PARTIAL/BLOCKED.
