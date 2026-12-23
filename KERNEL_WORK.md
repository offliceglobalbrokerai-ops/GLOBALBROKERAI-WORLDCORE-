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
