# Kernel child clone — Revocation audit evidence

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-04-revocation-process-tree-20261223`
- Branch: `work/04-revoke-audit-evidence-20261223`

## Primary assignment
Ensure revocation, denial and process termination outcomes are recorded with actor and reason while excluding secrets.

## Procedure
Inspect canonical source and tests first. Implement only evidence-based corrections. Preserve fail-closed behavior; do not create a parallel authority/revocation design. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical source is absent, mark BLOCKED with exact missing paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add audit completeness and tamper-detection tests.

## Handoff
Files inspected/changed; evidence; implementation; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
