# Child workstream
Parent: `work/kernel-04-revocation-process-tree-20261223`
Branch: `work/04-runtime-revocation-gates-20261223`

## Assignment
Runtime revocation: ensure revoked authorization blocks the next protected operation and terminates the full process tree; add revoke-vs-execute race tests.

## Rules
Inspect actual source first. Implement code and regression tests, not only documentation. Work only on this branch. No GitHub Actions, merge, rebase, deployment, force-push or destructive reset. Preserve fail-closed behavior. If canonical source is absent, record BLOCKED instead of inventing a replacement. Report exact commits and actual test outcomes; never claim unrun tests passed.

## Done means
Implementation exists, focused tests pass locally on a supported environment, and platform limitations are documented.

## Prepared next stage — after acceptance
After acceptance, integrate runtime gates with process-tree cleanup and test the complete revoke → deny next action → terminate descendants flow.

Do not start this stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator review — BLOCKED
Inspected `worldcore/kernel/runtime.py`, `worldcore/omega.py`, and `worldcore/plugins/sandbox.py`. `require_capability` is serialized only while checking and auditing the grant; it returns no revocable execution permit and does not keep a protected operation bound to the check. `revoke_capability` updates policy and audit state, but the sandbox supervisor exposes no active-process registry or revoke-by-execution handle. Therefore the current code cannot prove that revocation terminates an already-running plugin or closes the check-to-execution race. Implementing this safely requires an approved execution-permit/process-ownership contract spanning Kernel, OMEGA and the host supervisor. This branch is BLOCKED pending that contract; no speculative API or fake termination guarantee was added. Tests were not run.
