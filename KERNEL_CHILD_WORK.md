# Kernel child clone — Kernel regression suite organization

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-regression-suite-20261223`

## Primary assignment
Review focused test runner coverage, test isolation and ordering. Ensure focused and full suite commands are deterministic and don't rely on GitHub Actions.

## Procedure
Inspect source/tests first. Implement reproducible, deterministic tests and fix only confirmed defects. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run locally and record exact environment, command and output. Separate supported Linux behavior from Android/Termux/PRoot limitations.

## Acceptance
Focused tests pass locally and actual output is recorded; test coverage and platform limits are documented.

## Prepared follow-up (requires separate authorization)
Then add test selection for each kernel workstream and a clear local report.

## Handoff
Files inspected/changed; test cases; exact outputs; commit IDs; platform limits; COMPLETE/PARTIAL/BLOCKED.
