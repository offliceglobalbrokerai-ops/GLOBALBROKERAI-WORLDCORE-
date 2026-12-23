# Kernel child clone — Tenant storage boundaries

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-02-tenant-isolation-20261223`
- Branch: `work/02-tenant-storage-boundaries-20261223`

## Primary assignment
Audit database queries, file paths and storage adapters for tenant scoping. Do not invent filesystem isolation guarantees.

## Procedure
Inspect source/tests first; implement confirmed defects with focused regression and negative tests; preserve tenant isolation, actor binding, audit and fail-closed behavior. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not claim tests passed unless executed; mark missing contracts BLOCKED.

## Acceptance
Implementation plus passing focused local tests, exact commit/test evidence, and limitations documented.

## Prepared follow-up (requires separate authorization)
Then add adversarial path traversal and cross-tenant persistence tests.

## Handoff
Files inspected/changed; defects confirmed; implementation; tests/outputs; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
