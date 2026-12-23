# Kernel child clone — Worker backpressure

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-01-worker-lifecycle-20261223`
- Branch: `work/01-worker-backpressure-20261223`

## Primary assignment
Inspect queue limits, pending counts, provider concurrency and overload behavior. Add bounded admission where contracts permit.

## Procedure and constraints
Inspect actual source/tests first; implement confirmed defects with focused regression and negative tests; preserve tenant isolation, claim fencing, audit and fail-closed behavior. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and report exact outputs. Do not invent missing contracts or claim unverified platform guarantees.

## Acceptance
Code change, focused tests passing locally, exact commit/test evidence, and limitations documented. Otherwise report PARTIAL or BLOCKED.

## Prepared follow-up (requires separate authorization)
Then add load tests and document Android/PRoot capacity limits.

## Handoff report
Files inspected/changed; evidence; implementation; tests/outputs; commit IDs; remaining risks; COMPLETE/PARTIAL/BLOCKED.
