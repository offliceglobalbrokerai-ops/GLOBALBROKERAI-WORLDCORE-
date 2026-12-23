# Child workstream
Parent: `work/kernel-04-revocation-process-tree-20261223`
Branch: `work/04-runtime-revocation-gates-20261223`

## Assignment
Runtime revocation: ensure revoked authorization blocks the next protected operation and terminates the full process tree; add revoke-vs-execute race tests.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, integrate runtime gates with process-tree cleanup and test the complete revoke → deny next action → terminate descendants flow.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
