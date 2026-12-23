# Kernel child clone — Authority TTL and revocation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-05-cryptographic-authority-20261223`
- Branch: `work/05-authority-ttl-revocation-20261223`

## Primary assignment
Inspect authority key expiry, maximum TTL, rotation and revocation semantics. If canonical source is absent, report BLOCKED rather than creating a parallel layer.

## Procedure and constraints
Inspect actual canonical source/tests first. Do not fabricate a new authority system or trust root. Implement only evidence-based changes with focused cryptographic negative tests. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical code is missing, mark BLOCKED with paths and dependencies.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then test expired, revoked and stale authority keys against protected actions.

## Handoff
Files inspected/changed; canonical source location; evidence; tests/results; commit IDs; COMPLETE/PARTIAL/BLOCKED.
