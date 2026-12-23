# Kernel child clone 01 — Worker cancellation and recovery

## Execution state
**PREPARED — NOT STARTED.**
This branch is an assigned work package. No autonomous worker/agent has been launched.
Do not start execution until the coordinator explicitly authorizes it.

## Identity and branch ownership
- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent workstream: `work/kernel-01-worker-lifecycle-20261223`
- Assigned child branch: `work/01-worker-cancel-recovery-20261223`
- Exclusive responsibility: safe task cancellation, lease-loss handling, stale-task recovery, and prevention of late workers overwriting newer task ownership.

## Mission
Make the task worker lifecycle safe when a worker is cancelled, loses its lease, stalls during heartbeat I/O, crashes, or resumes after another worker has reclaimed the task. A stale worker must never publish a result or failure after its claim has expired or been replaced.

## Required source inspection
Read the current versions of:
- `worldcore/ai/worker.py`
- `worldcore/database.py`
- `tests/test_task_worker.py`
- Any task lifecycle API or cancellation contract directly used by those files.

Do not assume cancellation semantics. Identify whether cancellation means cooperative stop, durable cancellation state, or process termination. If no canonical contract exists, report the gap rather than inventing a public API.

## Required implementation tasks
1. Trace claim-token creation, lease renewal, stale recovery, completion, and failure transitions.
2. Ensure every state-changing completion is fenced by the current claim token.
3. Ensure lease renewal failure, storage exceptions, and heartbeat thread shutdown uncertainty prevent success/failure publication by that worker.
4. Define and implement safe cancellation only where the existing API and state model support it. Do not silently convert cancellation into success or ordinary failure.
5. Ensure stale recovery cannot reset a task that has a fresh lease, and that a reclaimed task receives a new fencing token.
6. Ensure late workers cannot overwrite the state/result of a newer claim.
7. Review thread shutdown and process interruption behavior; document what cannot be guaranteed by an in-process worker.
8. Add focused regression tests for cancellation, heartbeat exceptions, blocked heartbeat I/O, lease expiry, reclaim, stale completion, concurrent recovery, and restart/recovery where supported.

## Existing branch changes to audit first
This branch already contains a preliminary change in `worldcore/ai/worker.py` that treats a heartbeat thread which remains alive after the bounded join as lease loss, plus a regression test in `tests/test_task_worker.py`.
The assigned worker must inspect these changes, correct them if needed, and must not assume they are correct merely because they are present. Their tests have not yet been run in a local environment.

## Acceptance criteria
- Current claim token is required for every terminal transition.
- A stale or replaced claim cannot write result/error or change task state.
- Any uncertain lease ownership fails closed.
- Cancellation behavior is explicit, durable where required, and tested; unsupported cancellation guarantees are stated.
- Recovery is deterministic under concurrent attempts and does not steal a live lease.
- Focused tests pass locally; exact command, environment, and result are recorded.
- Full-suite status and known platform limitations are reported separately.
- No claim of production readiness without independent verification.

## Suggested local verification sequence
Run from the repository root in a supported Python environment:
```bash
python -m compileall -q worldcore tests
python -m pytest -q tests/test_task_worker.py
```
Then run the repository's documented Kernel test runner if its dependencies are installed. Do not use GitHub Actions.

## Boundaries
- Work only on this child branch.
- Do not merge, rebase, force-push, deploy, or reset destructively.
- Do not edit unrelated modules.
- Do not weaken tenant isolation, claim-token fencing, audit, or fail-closed behavior.
- Do not introduce external cloud, billing, or paid AI dependencies.
- Do not invent a cancellation API or claim OS-level process termination from a Python thread.
- If a dependency or required contract is missing, mark it **BLOCKED** with the exact path/reason.

## Required handoff report
Return:
1. Files inspected and changed.
2. Behavior and invariants implemented.
3. Commit IDs.
4. Exact test commands and actual outputs (or why they could not run).
5. Remaining risks and unsupported guarantees.
6. Explicit final state: COMPLETE, PARTIAL, or BLOCKED.

**Launch gate:** remain NOT STARTED until the coordinator gives an explicit start instruction.


## Prepared next stage — after acceptance
After acceptance, compare cancellation and stale recovery behavior with the sibling heartbeat workstream, add an integration regression test, and hand off exact evidence.

Do not start this next stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator implementation update — PARTIAL
Aligned cancellation/recovery branch with the heartbeat branch's lease contract. `TaskStore.renew_task_lease` now takes the worker's configured lease timeout and refuses renewal after expiry inside the conditional SQL UPDATE. `TaskWorker` passes that timeout to heartbeat renewal. Updated both lease-loss and blocked-heartbeat test doubles to accept the keyword argument, and added an expired-lease regression test. Commits: `b65dad36945091a25a067f0d4ddd828d6a326c83`, `53c1df82b2751a1b9cfba2e1d3459a987839ee40`, `f0fb3f28a956e2c925323d163690fac84538dd6b`, `35bb0f29bd124150b8a3a080035ea96448f86277`. Tests were NOT executed. Run `python -m compileall -q worldcore tests` and `python -m pytest -q tests/test_task_worker.py`. Cancellation API itself remains absent; this branch does not invent a public cancellation state/API. The branch retains bounded heartbeat join and marks uncertain shutdown as lease loss.


## Coordinator follow-up — PARTIAL
Aligned this branch with the worker heartbeat sibling: heartbeat shutdown now uses `join(timeout=min(heartbeat_interval + 1, 5.0))` so a long configured lease cannot cause an unbounded multi-day completion wait. Added a deterministic stuck-heartbeat test at the maximum seven-day lease; it verifies the worker fails closed and join is capped at five seconds. Commits: `5d7627ac8fdf70a82da8b72da8656a12f33bee5e`, `5973b0843b3f33272ec2e36986833b09a10d8ab4`. Tests were NOT executed.

## Lease-expiry completion gate — 2026-12-23

- `TaskStore.set_task_state` now requires a valid bounded lease timeout and includes the live-lease expiry predicate in the same SQLite conditional UPDATE that commits the terminal state.
- `TaskWorker` passes its configured lease timeout for both success and failure completion.
- A worker holding the old claim token cannot complete after lease expiry, even before stale-task recovery clears/reissues the claim.
- Added regression test `test_expired_claim_cannot_complete_before_stale_recovery`.
- Implementation is committed on this branch. Tests have **not** been executed; no GitHub Actions, merge, or deployment was used.
