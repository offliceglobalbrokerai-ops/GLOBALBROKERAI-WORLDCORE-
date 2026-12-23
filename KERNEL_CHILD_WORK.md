# Kernel child clone — Authority key compromise recovery

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-05-cryptographic-authority-20261223`
- Branch: `work/05-authority-compromise-recovery-20261223`

## Primary assignment
Review key compromise, emergency revocation, replacement and recovery procedures in the existing design. Do not write a new trust system.

## Procedure
Inspect canonical source and tests first. Do not fabricate a parallel ApprovalQuorum or authority system. Implement only evidence-based changes with focused tests. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output. Missing canonical source means BLOCKED with exact paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and risks.

## Prepared follow-up (requires separate authorization)
Then test that recovery cannot resurrect revoked authority or stale capabilities.

## Handoff
Files inspected/changed; source evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
