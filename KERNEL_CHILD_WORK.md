# Child workstream
Parent: `work/kernel-08-kernel-integration-tests-20261223`
Branch: `work/08-kernel-test-matrix-20261223`

## Assignment
Acceptance matrix: map each security invariant to positive/negative tests and mark platform support for Linux, Android and PRoot. Skipped tests are not passed.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, combine the test matrix with security invariants, fault injection and platform compatibility; produce a traceable test-to-requirement report.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
