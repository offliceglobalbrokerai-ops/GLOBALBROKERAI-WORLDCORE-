# Kernel child clone — Sandbox output and input caps

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-03-os-sandbox-20261223`
- Branch: `work/03-sandbox-output-caps-20261223`

## Primary assignment
Audit aggregate stdout/stderr, input size, encoding and memory pressure limits. Ensure streaming limits apply before unbounded buffering.

## Procedure
Inspect actual source and tests first. Implement confirmed defects with focused regression/negative tests. Preserve fail-closed behavior and do not claim unverified host controls or revocation guarantees. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Missing canonical source/contracts must be reported BLOCKED, not replaced with invented architecture.

## Acceptance
Implementation plus passing focused tests, or evidence-backed BLOCKED report; exact commit and limitations.

## Prepared follow-up (requires separate authorization)
Then add boundary and adversarial large-output tests.

## Handoff
Files inspected/changed; defects/evidence; implementation; tests/results; commit IDs; residual risks; COMPLETE/PARTIAL/BLOCKED.
