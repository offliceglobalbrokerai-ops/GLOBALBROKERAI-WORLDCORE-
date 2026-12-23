# Kernel child clone — Kernel release gate verification

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-08-kernel-integration-tests-20261223`
- Branch: `work/08-test-release-gates-20261223`

## Primary assignment
Define executable release gates for test status, sandbox enforcement, API auth, migrations and audit integrity. Keep unverified host enforcement as a hard blocker.

## Procedure
Inspect actual source, branch ancestry and tests first. Make only evidence-based changes. No merge, rebase, deployment, force-push, destructive reset or GitHub Actions. Run local tests and record exact output. Do not describe planned behavior as implemented or unverified behavior as ready.

## Acceptance
Verified source changes and passing focused tests, or an evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then test gate outcomes for pass, fail, degraded and unavailable states.

## Handoff
Files inspected/changed; evidence; tests/results; commit IDs; conflicts/risks; COMPLETE/PARTIAL/BLOCKED.
