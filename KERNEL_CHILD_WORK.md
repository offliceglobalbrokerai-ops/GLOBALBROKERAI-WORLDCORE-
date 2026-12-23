# Kernel child clone — Quorum nonce lifecycle

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-06-omega-quorum-nonce-20261223`
- Branch: `work/06-quorum-nonce-consumption-20261223`

## Primary assignment
Inspect nonce consumption for incomplete quorum, replay, staged approvals and finalization. Missing canonical source means BLOCKED.

## Procedure
Inspect canonical source and tests first. Do not fabricate a parallel ApprovalQuorum or authority system. Implement only evidence-based changes with focused tests. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output. Missing canonical source means BLOCKED with exact paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and risks.

## Prepared follow-up (requires separate authorization)
Then test partial vote delivery, retries, replay and restart semantics.

## Handoff
Files inspected/changed; source evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
