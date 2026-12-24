# Kernel Repair Planner

## Scope

The Repair Planner is an approval-gated orchestration component attached to
`Kernel.repair_planner`. Plan and approval metadata is persisted in the kernel
SQLite database. Recovery snapshots remain process-local and are never written
to the plan table. It converts Self-Doctor findings into bounded,
reviewable proposals. Findings are re-ranked with the shared deterministic
`fixed-severity-v1` prioritizer before proposals are created, so caller-supplied
input order cannot lower a critical finding beneath a lower-severity finding.
Each proposal carries `priority`, `priority_score`, `priority_rank`,
`priority_reason`, `priority_model`, `priority_floor_applied`, and
`reported_severity` alongside its separate repair-operation `risk`. The planner
also enforces minimum severity floors for SQLite integrity, audit-chain integrity,
module dependencies, and capability grants. A supplied diagnostic cannot downgrade
a known critical or high-impact check; the original reported severity remains
visible. It never derives executable code, shell commands, file paths, SQL, or
arbitrary operations from diagnostic evidence.

## Lifecycle

1. `create_plan()` creates a plan with a stable plan ID and SHA-256 digest over
   immutable diagnostic/proposal content; lifecycle state, approval metadata and
   runtime handler-availability flags are excluded so the digest remains stable
   across approval and restart transitions.
2. The operator reviews the exact proposal, risk, reversibility and adapter status.
3. `approve(plan_id, approver_id, plan_digest)` binds approval to that exact digest.
4. `execute(plan_id, approver_id)` requires the same approving operator and exactly
   one proposal with a trusted, allowlisted handler.
5. The handler must create a recovery snapshot, apply its operation and verify the
   result. A failed apply or verification invokes the handler's rollback.
6. `rollback(plan_id, approver_id)` compensates a verified repair with its stored
   snapshot and the original approving operator.

Every plan creation, approval, verified execution, failure and rollback outcome
is written to the kernel event/audit chain.

## Trusted repair handlers

A handler is registered only by trusted application code using
`RepairHandler(backup, apply, verify, rollback)`. The operation name must belong
to the built-in allowlist. API input cannot register or supply executable handlers.
No handler is registered by default in this release. Therefore proposals are
non-executable until a separately reviewed implementation is supplied.

## Risk boundary

- SQLite corruption and audit-chain integrity failures are critical and remain
  manual recovery proposals; this planner does not rewrite a damaged database or
  audit history.
- Dependency and capability reconciliation are high-risk proposals and are not
  automatically executable in this release.
- Sandbox readiness is informational/medium risk and cannot be fixed by changing
  a metadata flag.
- Approval is not a security certification or proof that a repair is safe.

## Current limitations

Plan and approval metadata survives process restart in the `kernel_repair_plans`
table. The planner deliberately does not persist arbitrary recovery snapshot
objects: handlers may return sensitive or non-serializable material, and this
release has no dedicated encrypted snapshot vault or key-rotation contract.
On load, each persisted plan is checked against its immutable-content digest.
A mismatch is quarantined as `integrity_error` and all actions are blocked.
After restart, a plan found in `executing`, `applied`, `rolling_back`,
`execution_failed`, or `rollback_failed` state is changed to
`recovery_required`; automatic retry and rollback are blocked.
An operator must perform a separately controlled manual recovery. Pending and
approved plans are restored, but all runtime handler-availability flags are reset
to unavailable after restart. A fresh plan must be created and approved after
trusted handler registration; a stale approval cannot activate a newly registered
handler. Durable plan state is not a substitute
for transactional event/audit coupling; expiry, retention, cross-process
concurrency controls, transactional coupling between plan writes and audit events,
and encrypted snapshot storage remain future hardening work.

## HTTP API

Authenticated operator endpoints are available:

- `POST /kernel/repair-plans` — create a plan from the current Self-Doctor report.
- `GET /kernel/repair-plans/{plan_id}` — read a plan.
- `POST /kernel/repair-plans/{plan_id}/approve` — approve the supplied `plan_digest`.
- `POST /kernel/repair-plans/{plan_id}/execute` — execute as the approving
  platform global administrator.
- `POST /kernel/repair-plans/{plan_id}/rollback` — compensate an applied plan
  as the approving platform global administrator.

The Self-Doctor endpoint and repair-plan endpoints require an authenticated
account session and jurisdiction roles. Self-Doctor and plan reads allow global
administrators, reviewers and auditors; plan creation allows global administrators
and reviewers; approval, execution and rollback require the global administrator
role. These account-managed paths use account bearer sessions rather than bypassing
authorization through the legacy operator-token middleware. The customer Kernel
Runtime panel includes the plan/approval/execution/rollback controls and displays
adapter availability.

## Python API

```python
plan = kernel.repair_planner.create_plan()
approved = kernel.repair_planner.approve(
    plan["plan_id"],
    approver_id="operator-id",
    plan_digest=plan["plan_digest"],
)
result = kernel.repair_planner.execute(
    plan["plan_id"], approver_id="operator-id"
)
# A verified applied plan can be compensated:
rolled_back = kernel.repair_planner.rollback(
    plan["plan_id"], approver_id="operator-id"
)
```

Execution raises if no trusted handler exists. Never register a handler from
untrusted input or expose handler registration to ordinary API clients.

## Tests

`tests/test_kernel_repair_planner.py` covers read-only planning, audit events,
digest-bound approval, actor binding, allowlist enforcement, backup-before-apply,
post-repair verification, automatic compensation on failure, explicit rollback,
Self-Doctor priority order and explanations, unknown-severity handling, minimum-
severity floors for critical checks, preservation of informational sandbox
advisories, plan/approval persistence across restart, fail-closed recovery state,
and quarantine of tampered persisted plans. `tests/test_auth_api.py` also covers
unauthenticated and non-privileged Self-Doctor access. These tests are source
additions; they have not been executed in this environment.

 
## In-process integrity revalidation

The immutable plan digest is revalidated immediately before approval, execution
and rollback, not only when plans are loaded after restart. If in-memory plan
content differs from the digest, the planner clears approval, persists an
`integrity_error` quarantine state, emits `kernel.repair.plan_integrity_rejected`,
and blocks the requested action. This protects the action boundary against
unexpected in-process mutation between plan creation/review and later use.
The digest is an integrity consistency check, not a cryptographic signature or
protection against an attacker who can rewrite both the database and application
process memory. The new tampering tests are source additions and have not been
executed in this environment.
