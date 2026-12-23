# Child workstream
Parent: `work/kernel-08-kernel-integration-tests-20261223`
Branch: `work/08-release-gates-20261223`

## Assignment
Release gates: inspect test runner, compile/lint and evidence reporting. Ensure sandbox/authority/audit blockers prevent production-ready status. No GitHub Actions.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.