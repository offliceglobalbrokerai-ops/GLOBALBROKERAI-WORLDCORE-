# Kernel child clone — Canonical kernel source baseline

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/09-integration-source-baseline-20261223`

## Primary assignment
Compare integration candidates and identify canonical source baseline, commit ancestry and conflicting implementations. Do not merge or rebase.

## Procedure
Inspect actual source, branch ancestry and tests first. Make only evidence-based changes. No merge, rebase, deployment, force-push, destructive reset or GitHub Actions. Run local tests and record exact output. Do not describe planned behavior as implemented or unverified behavior as ready.

## Acceptance
Verified source changes and passing focused tests, or an evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then prepare a non-destructive integration map with exact file-level conflicts and dependencies.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; conflicts/risks; COMPLETE/PARTIAL/BLOCKED.
