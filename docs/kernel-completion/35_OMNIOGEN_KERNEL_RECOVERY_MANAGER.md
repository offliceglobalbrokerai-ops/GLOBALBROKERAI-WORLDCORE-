# OMNIOGEN Kernel Recovery Manager

## Purpose

`KernelRecoveryManager` produces a read-only recovery assessment from the
existing Kernel health report, SQLite execution inventory and persisted repair
plans. It is an evidence aggregation layer, not a repair executor.

## Assessment

Call `kernel.recovery_manager.assess()` to receive:

- SQLite and audit-chain integrity findings;
- module dependency and capability-grant findings;
- aggregate queued/running/completed execution counts;
- stale queued/running execution count based on expired leases or a configurable
  stale timestamp threshold;
- counts of persisted repair plans by lifecycle status;
- pending ciphertext-cleanup count after a rollback that completed but could not
  remove its encrypted snapshot;
- priority-ranked recommendations with bounded metadata-only evidence.

The assessment is a sequential best-effort read across independent SQLite
operations, not one transactionally consistent database snapshot. Concurrent
execution changes may occur while the report is being assembled; the response
marks this as `consistency: best_effort_non_atomic`. For incident decisions,
quiesce relevant workers where possible and repeat the assessment.

The default stale threshold is 300 seconds. It may be configured between 1 and
604800 seconds. The optional `as_of` argument must be a timezone-aware ISO-8601
timestamp, enabling deterministic tests and controlled incident reviews.

## Safety boundary

- Assessment never writes to the database or audit log.
- It does not mark executions interrupted, replay jobs, restart workers, restore
  a database, modify module state, alter capability grants, or invoke handlers.
- Every recommendation is marked `requires_operator_approval: true` and
  `executable: false`.
- SQLite and audit-chain failures are P0/critical. The recommendation is to
  preserve evidence and independently verify backups; the manager never repairs
  or rewrites a damaged database or audit chain.
- Stale executions are P1/high and require external process-state review before
  an operator considers marking them interrupted. No automatic replay is allowed.
- Quarantined or recovery-required Repair Planner records are surfaced for
  manual review. Their diagnostic content and tenant identifiers are not copied
  into the recovery report.

## API

The component is exposed as `kernel.recovery_manager` and through the authenticated
operator endpoint `GET /kernel/recovery-assessment`. Access requires an account
with the global_admin, reviewer, or auditor jurisdiction role. The optional
`stale_after_seconds` query parameter is bounded from 1 to 604800 seconds. This
is a JSON API surface; a graphical Control Center screen is not claimed by this
implementation.

## Verification

`tests/test_kernel_recovery_manager.py` covers read-only behavior, critical
integrity prioritization, stale-execution detection, quarantined plan reporting,
threshold validation and timezone-aware timestamps. Source tests are added but
must be run in the project's supported local environment before release.
