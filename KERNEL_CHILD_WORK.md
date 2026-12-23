# Child workstream
Parent: `work/kernel-07-audit-checkpoints-20261223`
Branch: `work/07-audit-checkpoint-operations-20261223`

## Assignment
Checkpoint operations: implement or specify off-host checkpoint export/verification and key rotation/recovery. Add tamper, truncation, rollback and stale-backup tests.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, validate checkpoint export, storage, rotation and restore procedures against the checkpoint format; document off-host trust dependency.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.
