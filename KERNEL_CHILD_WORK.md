# Kernel child clone — Kernel operational documentation

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/09-integration-docs-operations-20261223`

## Primary assignment
Document actual implemented kernel behavior, setup, local tests, recovery, security limits and unsupported platforms; never describe planned features as shipped.

## Procedure
Inspect source and tests first. Make only evidence-based changes. Preserve local-first operation and kernel authority boundaries. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. Do not claim features or guarantees not proven by code and tests.

## Acceptance
Documentation or implementation matches actual source, focused checks pass locally, and limitations are explicit.

## Prepared follow-up (requires separate authorization)
Then prepare a release-readiness checklist linked to executable evidence.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; remaining gaps; COMPLETE/PARTIAL/BLOCKED.
