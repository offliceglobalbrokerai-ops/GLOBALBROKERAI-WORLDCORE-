# Child workstream
Parent: `work/kernel-04-revocation-process-tree-20261223`
Branch: `work/04-process-tree-termination-20261223`

## Assignment
Process tree: inspect spawn/session/group handling and implement reliable descendant termination with explicit failure state. Add tests for descendants holding inherited pipes.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, integrate descendant termination tests with runtime revocation gates and verify that uncertain cleanup remains a hard failure.

Do not self-start the next stage. Coordinator review and explicit authorization are required. No merge, rebase, deployment, force-push or GitHub Actions.
