# Kernel child clone — Quorum replay defense

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-06-omega-quorum-nonce-20261223`
- Branch: `work/06-quorum-replay-defense-20261223`

## Primary assignment
Audit signature replay, duplicate votes, reused nonces and request binding. Canonical source absent means BLOCKED, not a parallel implementation.

## Procedure and constraints
Inspect actual canonical quorum source/tests first. Do not invent a new quorum or trust-root implementation. Preserve fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and record exact output. If canonical source is absent, mark BLOCKED with exact paths.

## Acceptance
Verified implementation and passing focused tests, or evidence-backed BLOCKED report; exact commit and residual risks.

## Prepared follow-up (requires separate authorization)
Then add replay and cross-request substitution tests.

## Handoff
Files inspected/changed; source evidence; tests/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
