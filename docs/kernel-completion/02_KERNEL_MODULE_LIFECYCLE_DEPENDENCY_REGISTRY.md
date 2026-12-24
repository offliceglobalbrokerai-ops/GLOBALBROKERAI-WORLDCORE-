# Kernel Completion 02 — Module Registry, Lifecycle and Dependency Integrity

**Purpose:** make module registration, compatibility, activation, shutdown and removal deterministic and recoverable.
**Existing implementation:** `worldcore/kernel/registry.py`, `runtime.py`, `store.py`; tests in `tests/test_kernel.py` and `tests/test_kernel_operations.py`.
**Completion status:** implementation contract and acceptance plan.

## 1. Registry responsibilities

The registry is the authoritative metadata catalogue for modules. It owns canonical module ID, version, lifecycle state, declared dependencies, manifest digest/reference and lifecycle timestamps. It does not import, evaluate or execute uploaded module code.

Registration is declarative and inert. Package verification, artifact installation and execution are separate trust boundaries. The registry now bounds module/dependency identifiers, requires a tuple-shaped dependency declaration with unique canonical IDs, and rejects non-printable, non-ASCII, whitespace-padded or overlong version labels before mutating registry state. A successful registration must never be presented as a security certification.

## 2. Lifecycle state machine

Canonical states:
- `DISCOVERED`: package metadata found but not trusted or installed;
- `VALIDATED`: manifest, signature, digest and dependency constraints passed;
- `REGISTERED`: metadata persisted, inactive;
- `ENABLED`: eligible for authorized use;
- `QUIESCING`: new work rejected while active work drains/cancels;
- `DISABLED`: inactive, no new work;
- `FAILED`: activation or health check failed;
- `UNREGISTERED`: removed from active registry while historical records remain.

The current registry exposes registered/enabled/disabled. Add new states only with an explicit compatibility migration and a transition table. Each module also carries a persisted `kernel_api_constraint` (stable semantic-version range, default `*` for legacy registrations). Activation checks this range against `Kernel.API_VERSION` before changing state. On restart, previously enabled modules that are no longer API-compatible (or whose dependency chain cannot be enabled) are held in the in-memory `REGISTERED` state; their durable metadata and prior state are not overwritten. Operators can inspect and upgrade the module before re-enabling it. Existing public state values must not be reinterpreted.

## 3. Transition rules

- A module cannot register twice under the same tenant and module identity/version key.
- Dependencies must exist, be valid and satisfy declared version ranges before activation. The module's declared Kernel API range must also include the running Kernel API version; legacy modules without this metadata retain the wildcard compatibility default. The registry now supports stable MAJOR.MINOR.PATCH constraints using exact versions, comparison terms, caret ranges and tilde ranges; these constraints are persisted with module metadata, included in registration audit events, preserved through enable/disable transitions, and revalidated on enable and restart.
- Cycles are rejected with a diagnostic path.
- Dependencies are enabled before dependents.
- Dependents are quiesced/disabled before dependencies.
- An enabled module cannot be removed while active dependents or executions remain.
- Replacing a version is an upgrade transaction, not an in-place mutation of immutable package identity.
- Failed activation rolls back registry state and emits a failure audit event.
- Disable and unregister operations are idempotent where safe and reject illegal transitions explicitly.

## 4. Dependency contract

A dependency declaration includes:
- canonical module ID;
- semantic version range;
- optional/required flag;
- capability/API contract version;
- platform constraints;
- integrity digest or approved artifact reference.

Resolver behavior must be deterministic and offline-capable for already available packages. It must reject missing dependencies, cycles, incompatible versions, ambiguous candidates, revoked publishers and untrusted digests. It must not silently fetch or execute arbitrary remote code.

## 5. Transactional lifecycle algorithm

For enable:
1. acquire lifecycle lock or transaction-scoped lock;
2. load module and all dependency records;
3. validate tenant ownership and authorization;
4. compute topological activation order;
5. verify versions, manifests, artifact digests and policy;
6. verify required capabilities and configured resource budgets;
7. persist intent/transition marker;
8. perform only approved initialization through a separate runtime boundary;
9. commit enabled state after successful readiness;
10. emit durable audit/event record.

If any step fails, roll back state, release reservations and record a bounded failure reason. Never mark enabled before prerequisites pass.

For disable:
1. set quiescing / block new admission;
2. stop scheduled work;
3. cancel or drain active executions according to policy and deadline;
4. disable dependents in reverse topological order;
5. revoke module-scoped capabilities as required;
6. release reservations;
7. persist disabled state and audit result.

## 6. Upgrade and rollback

An upgrade creates a new immutable version record and validates it alongside the currently active version. It must:
- verify publisher signature and artifact digest;
- compare required capabilities and dependency ranges;
- identify data/schema migrations;
- create a backup/checkpoint where persistent module data is affected;
- run migration in an isolated restricted context;
- perform health/readiness checks;
- switch active version atomically;
- retain rollback metadata until the observation window closes.

Rollback restores the prior known-good version and compatible data snapshot. Never downgrade a database schema by guessing. If rollback cannot safely reverse a migration, the upgrade must use expand/contract migrations and a documented recovery plan.

## 7. Persistence and event consistency

Registry state and its audit/outbox event should be committed atomically where possible. If events are emitted after commit, use a durable outbox so a crash cannot leave a state change without its corresponding event. Event handlers must be idempotent and failures must not silently reverse a committed lifecycle transition.

The current synchronous in-process event bus is useful locally but is not a durable distributed event broker. The kernel must label this mode accurately.

## 8. Operational APIs

Provide authenticated, tenant-scoped operations for:
- list/get module metadata;
- register validated package metadata;
- inspect dependency graph and compatibility;
- enable/disable/quiesce;
- upgrade/rollback;
- unregister;
- view module health and lifecycle history.

Read operations must not expose secret configuration or foreign-tenant modules. Mutations require role and capability checks and must emit audit events.

## 9. Required tests

- duplicate identity/version and malformed identifiers;
- dependency missing, duplicate, self-reference and cycle;
- version range compatible/incompatible resolution;
- enable ordering and reverse disable ordering;
- prevent disabling dependency with active dependents;
- failed activation rollback and no false enabled state;
- concurrent enable/disable/upgrade operations;
- tenant-scoped registry access;
- unregister blocked by dependents or active execution;
- upgrade digest/signature mismatch;
- migration failure and rollback behavior;
- event/outbox replay and duplicate delivery;
- restart restores a valid dependency graph and state.

## 10. Completion gates

The registry is complete when lifecycle transitions are explicit, dependency resolution is version-aware and cycle-safe, operations are transactional/recoverable, and concurrent lifecycle changes cannot produce contradictory state. Until a separately reviewed runtime exists, enabled means “administratively enabled,” not “module code is running.”
