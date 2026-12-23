# Child workstream
Parent: `work/kernel-04-revocation-process-tree-20261223`
Branch: `work/04-process-tree-termination-20261223`

## Assignment
Process tree: inspect spawn/session/group handling and implement reliable descendant termination with explicit failure state. Add tests for descendants holding inherited pipes.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, integrate descendant termination tests with runtime revocation gates and verify that uncertain cleanup remains a hard failure.

Do not self-start the next stage. Coordinator review and explicit authorization are required. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator implementation update — PARTIAL
Reviewed `worldcore/plugins/sandbox.py`. This branch already records `termination_failed` when process-group termination fails and refuses to report successful execution after falling back to killing only the direct child. Added `test_supervisor_reports_process_group_termination_failure` to verify the failure is surfaced when group signaling is denied. Commit: `5aace4c1b3bb078c54c1ad0fbd5ec863fea42dc4`. Tests were NOT executed; run `python -m pytest -q tests/test_plugin_sandbox.py` on a supported POSIX host. Residual risk: Windows fallback uses direct-child termination; process-tree containment is not established by this code on Windows and must remain unavailable unless a verified job-object host integration exists.
