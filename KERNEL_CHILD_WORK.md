# Kernel child clone — Tenant cache isolation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-02-tenant-isolation-20261223`
- Branch: `work/02-tenant-cache-isolation-20261223`

## Primary assignment
Inspect caches and memoized lookups for missing tenant identity in keys; fix demonstrated cross-tenant collisions.

## Procedure
Inspect source/tests first; implement confirmed defects with focused regression and negative tests; preserve tenant isolation, actor binding, audit and fail-closed behavior. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not claim tests passed unless executed; mark missing contracts BLOCKED.

## Acceptance
Implementation plus passing focused local tests, exact commit/test evidence, and limitations documented.

## Prepared follow-up (requires separate authorization)
Then test invalidation after membership revocation.

## Handoff
Files inspected/changed; defects confirmed; implementation; tests/outputs; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
