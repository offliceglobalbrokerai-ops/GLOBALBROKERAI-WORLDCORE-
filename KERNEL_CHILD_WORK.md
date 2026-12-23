# Kernel child clone — Capability revocation checks

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-04-revocation-process-tree-20261223`
- Branch: `work/04-revoke-capability-checks-20261223`

## Primary assignment
Trace capability issuance, lookup, expiry and revocation at sensitive operations. Add tests for stale and revoked capabilities.

## Procedure
Inspect actual source and tests first. Implement confirmed defects with focused regression/negative tests. Preserve fail-closed behavior and do not claim unverified host controls or revocation guarantees. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Missing canonical source/contracts must be reported BLOCKED, not replaced with invented architecture.

## Acceptance
Implementation plus passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then audit direct-call paths for policy enforcement bypass.

## Handoff
Files inspected/changed; defects/evidence; implementation; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
