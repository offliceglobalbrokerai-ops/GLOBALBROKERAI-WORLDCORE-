# Kernel child clone — Tenant administrator boundaries

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-02-tenant-isolation-20261223`
- Branch: `work/02-tenant-admin-boundaries-20261223`

## Primary assignment
Audit tenant-admin versus global-admin permissions; tenant admins must not invoke global kernel controls.

## Required procedure
Inspect actual source and tests first. Confirm defects with evidence; implement source fixes and focused negative/regression tests. Preserve tenant boundaries, actor binding, audit and fail-closed behavior. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not invent missing APIs or claim unverified isolation.

## Acceptance
Code implementation, focused local tests passing, exact commit/test evidence, and platform/security limitations documented. Otherwise report PARTIAL or BLOCKED.

## Prepared follow-up (not auto-started)
Then add privilege escalation and role downgrade regression tests.
This follow-up is handed to the coordinator after acceptance and requires separate authorization.

## Handoff
List files inspected/changed, confirmed defects, fixes, test commands/results, commit IDs, remaining risks, and COMPLETE/PARTIAL/BLOCKED state.
