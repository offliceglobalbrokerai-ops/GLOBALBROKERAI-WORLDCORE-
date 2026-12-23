# Kernel child clone — Tenant membership revocation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-02-tenant-isolation-20261223`
- Branch: `work/02-tenant-membership-revocation-20261223`

## Primary assignment
Trace membership revocation to sessions, queued tasks and in-flight authorization; recheck at supported sensitive boundaries.

## Procedure
Inspect source/tests first; implement confirmed defects with focused regression and negative tests; preserve tenant isolation, actor binding, audit and fail-closed behavior. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not claim tests passed unless executed; mark missing contracts BLOCKED.

## Acceptance
Implementation plus passing focused local tests, exact commit/test evidence, and limitations documented.

## Prepared follow-up (requires separate authorization)
Then test revocation races with task claim and completion.

## Handoff
Files inspected/changed; defects confirmed; implementation; tests/outputs; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
