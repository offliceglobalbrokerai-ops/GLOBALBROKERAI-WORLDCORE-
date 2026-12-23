# Kernel child clone — In-flight operation revocation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-04-revocation-process-tree-20261223`
- Branch: `work/04-revoke-inflight-operations-20261223`

## Primary assignment
Determine where active operations recheck revocation and where cancellation is impossible. Implement checkpoints only at safe boundaries.

## Procedure
Inspect actual source and tests first. Implement confirmed defects with focused regression/negative tests. Preserve fail-closed behavior and do not claim unverified host controls or revocation guarantees. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Missing canonical source/contracts must be reported BLOCKED, not replaced with invented architecture.

## Acceptance
Implementation plus passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then test revocation immediately before and during protected steps.

## Handoff
Files inspected/changed; defects/evidence; implementation; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
