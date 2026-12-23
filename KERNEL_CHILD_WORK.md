# Kernel child clone 02 — Worker lease and heartbeat integrity

## Execution state
**PREPARED — NOT STARTED.**
No autonomous worker/agent has been launched. Do not execute this assignment until the coordinator explicitly authorizes it.

## Identity and ownership
- Repository: `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-`
- Parent workstream: `work/kernel-01-worker-lifecycle-20261223`
- Assigned branch: `work/01-worker-lease-heartbeat-20261223`
- Exclusive focus: correctness of lease timestamps, heartbeat renewal, atomic claim ownership, and recovery races. Clone 01 owns cancellation semantics; coordinate by documenting interfaces, but do not modify its branch.

## Mission
Establish a race-safe lease protocol for task workers. A lease renewal must prove ownership of the current claim; expiry and recovery must be atomic; an old worker must never complete a task after its claim has been replaced.

## Required source inspection
Inspect current source and tests before coding:
- `worldcore/database.py`
- `worldcore/ai/worker.py`
- `tests/test_task_worker.py`
- Related task API/tenant ownership code only where it directly affects lease authorization.

Read the actual branch versions. Do not assume the main branch or another child branch is the canonical source.

## Required work
1. Map the exact state transitions: queued → running → succeeded/failed, including claim token creation and clearing.
2. Verify claim acquisition and stale recovery are serialized in SQLite transactions and protected against concurrent workers.
3. Verify heartbeat renewal is conditional on task ID, running state, and the exact current claim token.
4. Verify renewal cannot resurrect an already expired/recovered claim. If the current schema cannot distinguish this safely, design a minimal compatible fencing/expiry correction and document migration impact.
5. Check lease timestamp representation, UTC handling, precision, and comparisons. Avoid mixing local time, wall-clock assumptions, or non-monotonic timestamps without an explicit contract.
6. Verify recovery uses the same configured lease policy as the worker and cannot reclaim a live lease due to mismatched timeout defaults.
7. Verify a new claim receives a fresh unpredictable fencing token and all terminal writes require that token.
8. Test simultaneous heartbeat vs recovery, simultaneous recovery attempts, stale-token renewal, renewal after reclaim, duplicate completion, and cross-tenant claim attempts.
9. Inspect thread scheduling and database lock behavior. Do not claim distributed correctness beyond the guarantees actually provided by SQLite and the deployment topology.
10. Add focused regression tests and document schema compatibility and platform constraints.

## Existing code to review
Current worker code starts a heartbeat thread at roughly one-third of the configured lease duration and records lease loss if renewal returns false or raises. The store uses a claim token and SQLite conditional updates for renewal/completion, and stale recovery requeues expired running tasks.
Do not accept these mechanisms without race analysis. In particular, check whether a heartbeat that begins before expiry can renew after the lease should have expired, and whether recovery and renewal serialize to the intended winner.

## Acceptance criteria
- Claim, renewal, recovery, and terminal completion have explicit atomic ownership rules.
- Stale tokens cannot renew, complete, or fail tasks.
- Expired leases cannot be revived after ownership has passed to another worker.
- Concurrent recovery does not double-claim or corrupt state.
- Tenant-scoped work remains inaccessible to an unscoped worker.
- Focused tests pass locally and actual output is recorded.
- Any unsupported distributed/clock guarantees are explicitly stated.
- No GitHub Actions, merge, rebase, deployment, force-push, or destructive reset.

## Suggested local verification
From repository root, in a supported Python environment:
```bash
python -m compileall -q worldcore tests
python -m pytest -q tests/test_task_worker.py
```
Then run the documented Kernel test runner if dependencies are available. These commands are instructions only; do not report them as executed unless they were actually run.

## Boundaries
- Work only on this child branch.
- Do not implement cancellation APIs (owned by clone 01).
- Do not weaken tenant isolation, claim-token fencing, audit, or fail-closed behavior.
- Do not introduce cloud services or paid dependencies.
- Do not claim multi-host lease safety without a supported shared database and clock/lease design.
- If the required contract or source is absent, mark **BLOCKED** and identify the exact dependency.

## Required handoff
Report files inspected/changed, race conditions found, invariants implemented, migration effects, commit IDs, exact test commands and outputs, remaining risks, and final state COMPLETE/PARTIAL/BLOCKED.

**Launch gate: remain NOT STARTED until explicit coordinator authorization.**


## Prepared next stage — after acceptance
After acceptance, verify heartbeat/lease behavior together with cancellation and crash recovery; add an integration race test and report remaining clock/database limits.

Do not start this next stage automatically. Wait for coordinator review and explicit authorization. No merge, rebase, deployment, force-push or GitHub Actions.


## Coordinator implementation update — PARTIAL
Changed `worldcore/database.py`, `worldcore/ai/worker.py`, and `tests/test_task_worker.py`. Lease renewal now requires the current claim token AND an unexpired lease in the same conditional SQLite UPDATE, using the worker's configured lease timeout. Heartbeat thread is joined before terminal completion so it cannot race a later completion write. Added tests for expired lease renewal rejection and timeout-policy behavior; updated the lease-loss test double for the new keyword argument. Commits: `d732560ebd414be05a55629d01fece57e92bd742`, `8448e13f677e11852ae22b6d558e0f2aca746995`, `1594fe3181a8a517e40573ef5a442c9274ac627a`. Tests were NOT executed: GitHub file API cannot run pytest and no local clone is attached to this execution. Must run `python -m compileall -q worldcore tests` and `python -m pytest -q tests/test_task_worker.py` in the repository before COMPLETE. Residual risk: SQLite lease time uses host wall clock; this is a single-database coordination contract, not proof of multi-host distributed scheduling.


## Coordinator follow-up — PARTIAL
Follow-up concurrency hardening: added a separate-connection race regression using two TaskStore instances and a barrier to race renewal against stale recovery for an already expired claim. The test asserts renewal is denied, recovery requeues exactly once, and the task remains queued. Added explicit rejection coverage for zero, negative, excessive, boolean, float, string and null lease timeouts. Strengthened the stale-recovery test to assert the old fencing token cannot renew after a replacement claim. Commit: `b18f150e558321d7520ec1eecd2af95ab79dfe55`. Tests were NOT executed; no local repository checkout is mounted in this session. Run `python -m compileall -q worldcore tests` and `python -m pytest -q tests/test_task_worker.py` in the user's repository. This test exercises two SQLite connections on one host, not multi-host clock safety.


## Coordinator follow-up — PARTIAL
Additional lifecycle defect fixed: heartbeat shutdown previously joined for `heartbeat_interval + 1`, which could block task completion for up to multiple days when the configured lease was large (maximum seven days). Join is now capped at five seconds; if the heartbeat thread remains alive, completion fails closed as lease-lost. Added a deterministic test using a stuck heartbeat thread and the maximum lease value to verify the bound. Commits: `788afb5abae82daeb4efa9f94d5aca200679a573`, `8022053020e4d00c8ea68514c520078a9ab070b3`. Tests were NOT executed.

## Lease-expiry completion gate — 2026-12-23

- `TaskStore.set_task_state` now requires a valid bounded lease timeout and includes the live-lease expiry predicate in the same SQLite conditional UPDATE that commits the terminal state.
- `TaskWorker` passes its configured lease timeout for both success and failure completion.
- A worker holding the old claim token cannot complete after lease expiry, even before stale-task recovery clears/reissues the claim.
- Added regression test `test_expired_claim_cannot_complete_before_stale_recovery`.
- Implementation is committed on this branch. Tests have **not** been executed; no GitHub Actions, merge, or deployment was used.
