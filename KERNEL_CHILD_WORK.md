# Kernel child clone — Quorum state recovery

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-06-omega-quorum-nonce-20261223`
- Branch: `work/06-quorum-state-recovery-20261223`

## Primary assignment
Review durable pending approvals and nonce state across restart, stale backup and rollback. Do not claim anti-rollback without external trust anchor.

## Procedure
Inspect actual source/tests first. Implement only evidence-based changes with focused tests. An audit hash chain in the same database is not an external trust anchor; do not claim tamper-proof or off-host protection without independent verification. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add restart and stale-backup replay tests.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
