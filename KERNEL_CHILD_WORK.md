# Kernel child clone — Tenant migration safety

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-02-tenant-isolation-20261223`
- Branch: `work/02-tenant-migration-safety-20261223`

## Primary assignment
Review tenant schema migrations, foreign keys, legacy rows and rollback behavior; preserve valid data and fail closed on ambiguous ownership.

## Procedure and safety rules
Inspect actual source and tests first. Implement only evidence-based changes with focused tests. Keep plugin execution disabled unless genuine host enforcement is verified. Do not equate configuration with enforcement. Preserve fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Android/Termux/PRoot limitations must be stated honestly.

## Acceptance
Source implementation or an evidence-backed BLOCKED report, focused test outcomes, exact commit and explicit platform limits.

## Prepared follow-up (requires separate authorization)
Then test representative legacy database upgrades and document rollback limits.

## Handoff
Files inspected/changed; evidence of enforcement; tests/results; commit IDs; unsupported controls; COMPLETE/PARTIAL/BLOCKED.
