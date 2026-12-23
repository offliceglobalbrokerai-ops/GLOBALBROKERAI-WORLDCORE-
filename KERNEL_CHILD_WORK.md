# Kernel child clone — Revocation-safe recovery

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-04-revocation-process-tree-20261223`
- Branch: `work/04-revoke-recovery-safety-20261223`

## Primary assignment
Verify database restore/recovery cannot resurrect revoked permissions or stale claims. Identify durable revocation state source.

## Procedure
Inspect canonical source and tests first. Implement only evidence-based corrections. Preserve fail-closed behavior; do not create a parallel authority/revocation design. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical source is absent, mark BLOCKED with exact missing paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add stale-backup and recovery regression tests.

## Handoff
Files inspected/changed; evidence; implementation; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
