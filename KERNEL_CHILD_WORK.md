# Kernel child clone — Worker lifecycle observability

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-01-worker-lifecycle-20261223`
- Branch: `work/01-worker-observability-20261223`

## Primary assignment
Add safe structured lifecycle diagnostics for claim, lease renewal/loss, stale recovery, and terminal outcomes. Do not expose prompts, claim tokens, credentials, or tenant-private data. Verify health reporting distinguishes unavailable, degraded, and unverified states.

## Procedure
Inspect source and tests first. Implement only evidence-based changes with regression tests. Preserve tenant boundaries, claim fencing, audit integrity, and fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push, or destructive reset. Run tests locally; record exact commands and outputs. Do not claim tests passed unless executed.

## Acceptance
Safe diagnostics implemented, focused tests pass locally, no sensitive values leak, and limitations are documented.

## Prepared follow-up (requires separate authorization)
Define and test health counters and stale-lease alert conditions; document operational thresholds without claiming a monitoring service exists.

## Handoff
List files, implementation, tests/outputs, commit IDs, residual risks, and COMPLETE/PARTIAL/BLOCKED state.
