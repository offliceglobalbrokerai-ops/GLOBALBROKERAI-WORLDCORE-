# Kernel child clone — Filesystem sandbox boundary

**State: PREPARED — NOT STARTED.** Wait for explicit coordinator authorization.

- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent: `work/kernel-03-os-sandbox-20261223`
- Branch: `work/03-sandbox-filesystem-isolation-20261223`

## Primary assignment
Review mount/root filesystem restrictions, writable paths, symlink traversal and cleanup. Do not claim isolation if mount setup is absent.

## Procedure and safety
Inspect actual source/tests first. Implement only evidence-based changes with focused tests. Do not equate launcher configuration with host enforcement; keep execution disabled unless verified. Preserve fail-closed behavior. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Run tests locally and report exact output. Mark unsupported Android/PRoot controls unavailable or BLOCKED.

## Acceptance
Source changes and passing focused tests, or evidence-backed BLOCKED report; exact commit and platform limitations.

## Prepared follow-up (requires separate authorization)
Then add escape and path traversal tests on a supported host.

## Handoff
Files inspected/changed; enforcement evidence; test commands/results; commit IDs; risks; COMPLETE/PARTIAL/BLOCKED.
