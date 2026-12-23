# Kernel child clone — Off-host checkpoint storage contract

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-07-audit-checkpoints-20261223`
- Branch: `work/07-audit-checkpoint-storage-20261223`

## Primary assignment
Define a minimal storage adapter contract for independently retained checkpoints. Do not connect external services or introduce credentials without approval.

## Procedure
Inspect actual source/tests first. Implement only evidence-based changes with focused tests. An audit hash chain in the same database is not an external trust anchor; do not claim tamper-proof or off-host protection without independent verification. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add adapter contract tests with a local fake and failure modes.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
