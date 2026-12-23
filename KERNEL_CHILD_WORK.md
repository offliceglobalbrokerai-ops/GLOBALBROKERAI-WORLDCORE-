# Kernel child clone — Cgroup v2 resource enforcement

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-03-os-sandbox-20261223`
- Branch: `work/03-sandbox-cgroup-limits-20261223`

## Primary assignment
Inspect cgroup v2 setup and actual process attachment/limits. Distinguish configured values from enforced values.

## Procedure and safety rules
Inspect actual source and tests first. Implement only evidence-based changes with focused tests. Keep plugin execution disabled unless genuine host enforcement is verified. Do not equate configuration with enforcement. Preserve fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally; record exact commands and outputs. Android/Termux/PRoot limitations must be stated honestly.

## Acceptance
Source implementation or an evidence-backed BLOCKED report, focused test outcomes, exact commit and explicit platform limits.

## Prepared follow-up (requires separate authorization)
Then run supported Linux host tests or mark enforcement BLOCKED with evidence.

## Handoff
Files inspected/changed; evidence of enforcement; tests/results; commit IDs; unsupported controls; COMPLETE/PARTIAL/BLOCKED.
