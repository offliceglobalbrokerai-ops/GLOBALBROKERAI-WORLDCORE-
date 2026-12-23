# Kernel child clone — Quorum approval expiry

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-06-omega-quorum-nonce-20261223`
- Branch: `work/06-quorum-expiry-policy-20261223`

## Primary assignment
Review expiry/TTL for approvals, signatures and pending votes. Do not invent expiry defaults without an approved policy.

## Procedure
Inspect canonical source and tests first. Do not fabricate a parallel ApprovalQuorum or authority system. Implement only evidence-based changes with focused tests. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output. Missing canonical source means BLOCKED with exact paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and risks.

## Prepared follow-up (requires separate authorization)
Then test stale approvals, clock boundaries and policy-version changes.

## Handoff
Files inspected/changed; source evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
