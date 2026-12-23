# Kernel child clone — Session-to-tenant binding

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-02-tenant-isolation-20261223`
- Branch: `work/02-tenant-session-binding-20261223`

## Primary assignment
Trace authenticated actor, organization membership and tenant identity from request through task/resource access. Add negative spoofing tests.

## Required procedure
Inspect actual source and tests first. Confirm defects with evidence; implement source fixes and focused negative/regression tests. Preserve tenant boundaries, actor binding, audit and fail-closed behavior. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not invent missing APIs or claim unverified isolation.

## Acceptance
Code implementation, focused local tests passing, exact commit/test evidence, and platform/security limitations documented. Otherwise report PARTIAL or BLOCKED.

## Prepared follow-up (not auto-started)
Then audit all tenant-scoped API routes for identity propagation.
This follow-up is handed to the coordinator after acceptance and requires separate authorization.

## Handoff
List files inspected/changed, confirmed defects, fixes, test commands/results, commit IDs, remaining risks, and COMPLETE/PARTIAL/BLOCKED state.
