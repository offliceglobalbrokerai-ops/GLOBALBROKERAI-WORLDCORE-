# Kernel child clone — External checkpoint signing

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-07-audit-checkpoints-20261223`
- Branch: `work/07-audit-checkpoint-signing-20261223`

## Primary assignment
Inspect checkpoint design and identify a separate signer/trust boundary. Do not store signing keys beside the audit DB or claim off-host protection without independent custody.

## Procedure
Inspect actual source/tests first. Implement only evidence-based changes with focused tests. An audit hash chain in the same database is not an external trust anchor; do not claim tamper-proof or off-host protection without independent verification. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact output.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then test signature verification, signer rotation and key revocation.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
