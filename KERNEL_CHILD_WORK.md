# Kernel child clone — Audit restore validation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-07-audit-checkpoints-20261223`
- Branch: `work/07-audit-restore-validation-20261223`

## Primary assignment
Review backup/restore paths for audit chain integrity, checkpoint comparison and stale-state risks. Do not claim anti-rollback without independent anchor.

## Procedure
Inspect source/tests first. Implement evidence-based changes with focused tests. Keep secret data out of audit records while retaining accountability. Do not claim anti-rollback or off-host tamper resistance without an independent trust anchor. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output.

## Acceptance
Implementation plus passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add restore tests for valid, stale and tampered backups.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
