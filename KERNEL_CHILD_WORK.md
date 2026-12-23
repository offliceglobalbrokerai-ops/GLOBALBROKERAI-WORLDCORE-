# Kernel child clone — Kernel API contract consistency

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/09-integration-api-contracts-20261223`

## Primary assignment
Audit API routes, schemas, status codes and auth behavior against kernel service contracts; fix proven drift and add contract tests.

## Procedure
Inspect actual source, branch ancestry and tests first. Make only evidence-based changes. No merge, rebase, deployment, force-push, destructive reset or GitHub Actions. Run local tests and record exact output. Do not describe planned behavior as implemented or unverified behavior as ready.

## Acceptance
Verified source changes and passing focused tests, or an evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then prepare compatibility notes for versioned API evolution.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; conflicts/risks; COMPLETE/PARTIAL/BLOCKED.
