# Child workstream
Parent: `work/kernel-03-os-sandbox-20261223`
Branch: `work/03-sandbox-resource-limits-20261223`

## Assignment
Sandbox limits: harden timeout, aggregate output/input limits, pipe handling and failure reporting. Add tests; launcher configuration alone is never proof of isolation.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, integrate CPU/memory/process/output limits with the host-enforcement evidence and add boundary tests on a supported Linux host.

Do not self-start the next stage. Coordinator review and explicit authorization are required. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator implementation update — PARTIAL
Reviewed `worldcore/plugins/sandbox.py`, `tests/test_plugin_sandbox.py`, and `tests/test_plugin_sandbox_fail_closed.py`. The branch already contains finite-positive timeout validation, strict positive integer input/output limits, a serialized request cap, bounded streaming reads, a shared stdout+stderr byte budget, timeout termination and pipe-closure checks. Existing tests cover oversized input, combined output overflow and timeout. No additional code change was justified by this focused review. Tests were NOT executed; run `python -m pytest -q tests/test_plugin_sandbox.py tests/test_plugin_sandbox_fail_closed.py` locally. Residual risk: configured limits are process I/O controls, not OS-enforced CPU/memory/PID/cgroup limits; host enforcement remains BLOCKED until a trusted host implementation exists.
