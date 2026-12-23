# Kernel child clone — Plugin disable enforcement

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-04-revocation-process-tree-20261223`
- Branch: `work/04-revoke-plugin-disable-20261223`

## Primary assignment
Ensure disabled/revoked plugins cannot start new work and define safe behavior for already-running work.

## Procedure and constraints
Inspect actual source/tests first. Implement confirmed defects with focused regression tests. Never report process-tree termination unless verified; do not create a new credential or revocation architecture. Preserve fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output; missing canonical source is BLOCKED.

## Acceptance
Implementation plus passing focused tests, or evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then test disable races with concurrent plugin submissions.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
