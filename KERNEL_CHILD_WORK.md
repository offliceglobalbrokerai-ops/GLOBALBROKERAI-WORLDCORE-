# Kernel child clone — Fail-closed revocation failures

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-04-revocation-process-tree-20261223`
- Branch: `work/04-revoke-fail-closed-20261223`

## Primary assignment
Exercise policy store, audit and revocation dependency outages. Protected actions must deny when required evidence is unavailable.

## Procedure
Inspect canonical source and tests first. Implement only evidence-based corrections. Preserve fail-closed behavior; do not create a parallel authority/revocation design. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical source is absent, mark BLOCKED with exact missing paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add fault-injection tests for each dependency outage.

## Handoff
Files inspected/changed; evidence; implementation; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
