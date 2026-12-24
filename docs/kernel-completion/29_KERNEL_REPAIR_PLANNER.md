# Kernel Repair Planner

## Scope

The Repair Planner is an approval-gated orchestration component attached to
`Kernel.repair_planner`. Plan and approval metadata is persisted in the kernel SQLite database. Recovery
snapshots are stored separately as opaque ciphertext only when a trusted snapshot
codec is explicitly configured. The storage layer rejects ciphertext larger than
16 MiB before writing it to SQLite. The codec must provide authenticated encryption,
key management outside the customer database, and context binding to the plan and
operation. The kernel stores a SHA-256 digest of ciphertext for corruption detection;
that digest is not a substitute for authenticated encryption. It converts Self-Doctor findings into bounded,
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
table. The planner never persists plaintext or arbitrary recovery snapshot objects.
Without a configured trusted codec, snapshots remain process-local and an applied
plan becomes `recovery_required` after restart. With a codec, only non-empty
ciphertext bytes are stored in the separate `kernel_repair_snapshots` table.
The codec is responsible for authenticated encryption, key lifecycle, and binding
the ciphertext to the supplied plan/operation context. If ciphertext integrity or
decryption fails, the plan is quarantined as `recovery_required` and rollback is
blocked. A successful rollback persists the `rolled_back` state before attempting ciphertext
cleanup. If cleanup fails, the truthful rollback state is preserved and the plan
records `snapshot_cleanup: pending`; the leftover ciphertext is inert and can be
removed by a later maintenance process. Ciphertext input is capped at 16 MiB. The
restore path uses an explicit failure sentinel, so a codec may legitimately restore
a snapshot whose value is `None`. In-flight states
remain manual-recovery cases after restart because the exact point of interruption
is uncertain.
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
and production codec/key lifecycle remain future hardening work.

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
quarantine of tampered persisted plans, snapshot size-limit enforcement, cleanup
failure handling, and restoration of a legitimate `None` snapshot. `tests/test_auth_api.py` also covers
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


## Encrypted snapshot codec contract

Pass `repair_snapshot_codec` to `Kernel(...)`. The trusted codec must expose
`seal(snapshot, context) -> non-empty bytes` and
`open(ciphertext, context) -> snapshot`. Production implementations must use
authenticated encryption (AEAD), bind the plan ID and operation as associated
context, keep keys outside the customer database, support key rotation, and fail
closed on authentication errors. The built-in SQLite layer stores ciphertext only
and verifies its SHA-256 digest before decryption. No default codec or encryption
key is supplied by the Kernel. The test codec is deliberately non-cryptographic
and is not suitable for production.
