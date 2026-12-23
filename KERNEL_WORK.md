# Kernel workstream 01 — Worker lifecycle

## Scope
Durable task lifecycle, claim/lease correctness, heartbeat, idempotency, stale recovery, fencing tokens, cancellation, retry policy and descendant process cleanup.

## Required audit
- Inspect `worldcore/ai/worker.py`, `worldcore/database.py`, task routes in `worldcore/app.py`, and all worker/store tests.
- Verify stale workers cannot complete after lease expiry or a newer claim.
- Verify duplicate delivery cannot cause duplicate side effects.
- Verify heartbeat loss cancels work and completion requires the current claim token.
- Verify recovery uses the configured lease policy and is bounded.

## Acceptance
Add positive and adversarial regression tests. Run focused tests locally and record exact command, interpreter, result and limitations. Do not claim tests passed unless executed.

## Boundaries
No GitHub Actions. No deploy, force-push or merge. Preserve local-first operation. Do not weaken tenant boundaries or sandbox fail-closed behaviour.

## Prepared next stage — after primary work is accepted
After all worker lifecycle substreams are accepted, reconcile claim/lease/recovery contracts, resolve conflicts, and produce a single regression-tested lifecycle handoff. Do not merge automatically.

This stage is prepared only. It requires coordinator review and explicit authorization; do not self-start, merge, rebase or deploy.


## Coordinator implementation update — PARTIAL
Coordinator has implemented the same lease-expiry predicate and worker timeout propagation on both child branches `work/01-worker-lease-heartbeat-20261223` and `work/01-worker-cancel-recovery-20261223` to avoid incompatible interfaces. The heartbeat branch also uses bounded join and marks a still-running heartbeat thread as lease loss. These branches are still separate and have not been merged or tested locally. Reconcile their shared `worldcore/ai/worker.py`, `worldcore/database.py`, and `tests/test_task_worker.py` changes before integration. No cancellation API was invented.


## Coordinator follow-up — PARTIAL
Follow-up reconciliation: both child branches now carry the same bounded heartbeat shutdown contract (`join(timeout=min(heartbeat_interval + 1, 5.0))`) and deterministic stuck-heartbeat test for the maximum lease. This avoids an earlier interface/behavior mismatch between the sibling branches. Commits: heartbeat branch `788afb5abae82daeb4efa9f94d5aca200679a573`, `8022053020e4d00c8ea68514c520078a9ab070b3`; recovery branch `5d7627ac8fdf70a82da8b72da8656a12f33bee5e`, `5973b0843b3f33272ec2e36986833b09a10d8ab4`. The branches remain divergent and unmerged. Tests were not run.

## Lease-expiry completion gate — 2026-12-23

Both child worker branches now enforce expiry at the terminal-state commit boundary: `TaskStore.set_task_state` performs a conditional update requiring the same claim token and a still-live lease; `TaskWorker` supplies its configured lease duration. Regression coverage was added for stale completion before recovery. The sibling branches remain separate and unmerged. Tests remain unexecuted.
