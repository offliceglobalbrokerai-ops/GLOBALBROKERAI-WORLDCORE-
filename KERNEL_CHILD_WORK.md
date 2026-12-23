# Child workstream
Parent: `work/kernel-06-omega-quorum-nonce-20261223`
Branch: `work/06-nonce-durable-state-20261223`

## Assignment
Nonce lifecycle: locate canonical quorum implementation first. Define atomic batch/staged approval semantics and durable nonce state; test partial quorum, replay and crash recovery.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, reconcile nonce durability with quorum staged-approval semantics and test replay behavior across restart and recovery.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
