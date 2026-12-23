# Kernel child clone — Linux namespace capability probe

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-03-os-sandbox-20261223`
- Branch: `work/03-sandbox-namespace-probe-20261223`

## Primary assignment
Inspect namespace implementation and host capability detection. Distinguish available, unavailable, degraded and unverified; never infer enforcement from configuration.

## Procedure and safety rules
Inspect actual source and tests first. Implement only evidence-based changes with focused tests. Keep plugin execution disabled unless genuine host enforcement is verified. Do not equate configuration with enforcement. Preserve fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Android/Termux/PRoot limitations must be stated honestly.

## Acceptance
Source implementation or an evidence-backed BLOCKED report, focused test outcomes, exact commit and explicit platform limits.

## Prepared follow-up (requires separate authorization)
Then add host-specific probe tests and an Android/PRoot capability report.

## Handoff
Files inspected/changed; evidence of enforcement; tests/results; commit IDs; unsupported controls; COMPLETE/PARTIAL/BLOCKED.
