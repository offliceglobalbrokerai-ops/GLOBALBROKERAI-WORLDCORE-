# Event, Audit and Reliability Contract

**ID:** META-EVENT-001  
**Version:** 1.0.0  
**Status:** Proposed reliability contract based on current event/store boundaries

## 1. Current baseline

The current Kernel persists events to SQLite through KernelStore and publishes them to the in-process EventBus. This provides a local event record and in-process notification abstraction. It does not establish durable cross-process delivery, consumer acknowledgements, distributed ordering or exactly-once processing.

## 2. Event categories

Keep separate:
- domain events: business facts that have occurred;
- integration events: facts published for other bounded contexts;
- audit records: security/compliance evidence;
- operational telemetry: health, latency and resource signals.

An event notification is not automatically an audit record. Audit retention and integrity may require stricter controls.

## 3. Event envelope

```json
{
  "event_id": "opaque-id",
  "event_type": "kernel.module.enabled",
  "event_version": "1.0",
  "occurred_at": "2026-01-01T00:00:00Z",
  "producer": "worldcore.kernel",
  "tenant_id": null,
  "workspace_id": null,
  "correlation_id": "opaque-id",
  "causation_id": null,
  "subject_ref": "module-id",
  "payload": {}
}
```

Tenant/workspace fields may be null for host-level operations. Never fabricate a tenant context for system events.

## 4. Reliability semantics

For the initial local kernel:
- publication is in-process;
- SQLite append is the durable local record;
- subscribers must not assume replay or acknowledgement unless explicitly implemented;
- event payload serialization must remain bounded and safe;
- duplicate handling is required for future external consumers.

For future distributed delivery:
- use an outbox transaction to commit state and event intent atomically;
- use an inbox/deduplication key per consumer;
- retry with bounded exponential backoff;
- isolate poison events;
- document ordering guarantees;
- provide replay controls with authorization and audit.

Do not claim exactly-once delivery. Practical systems generally implement at-least-once delivery plus idempotent consumers.

## 5. Audit record contract

Audit record should include:
- audit_id;
- actor/service identity;
- tenant/workspace context when applicable;
- action and resource reference;
- decision and outcome;
- policy version;
- correlation and causation references;
- timestamp;
- minimal structured details.

Do not place passwords, API keys, session tokens, payment credentials or full sensitive prompts in audit payloads.

## 6. Retention and integrity

Define retention per record category. Audit deletion and modification require restricted administrative controls. For tamper evidence, consider append-only storage, signed checkpoints or external immutable archival after threat and cost review. Hash chaining alone does not prevent an attacker with full storage control from rewriting the entire chain unless anchors are protected.

## 7. Worker reliability

Current WorkerSupervisor is pull-driven and uses bounded restart attempts/backoff. A host scheduler must call check_workers(). A restarted worker may not know whether an interrupted operation already caused an external side effect. Work execution therefore needs idempotency keys and operation-state reconciliation.

Current Kernel worker ownership is held in an in-memory mapping. Persistence and reconciliation across host restarts are future work.

## 8. Health model

Separate:
- liveness: process is alive;
- readiness: can accept work;
- dependency health: required dependencies available;
- functional health: representative operation succeeds;
- capacity: resource budgets remain.

A health response must not expose internal secrets or infrastructure details to unauthorized callers.

## 9. Acceptance criteria

- Event IDs are unique.
- Event persistence failure is surfaced to the caller.
- Consumers can safely deduplicate.
- Audit data excludes secrets.
- Worker restart does not blindly replay a non-idempotent external action.
- Worker ownership recovery behavior is documented and tested before production use.
- Backup restore is exercised before claiming recoverability.
