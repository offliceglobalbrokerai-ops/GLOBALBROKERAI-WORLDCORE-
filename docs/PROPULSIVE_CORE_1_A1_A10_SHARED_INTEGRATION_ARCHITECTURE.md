# CORE 1 — A1–A10 SHARED INTEGRATION ARCHITECTURE

Status date: 2026-12-21  
Branch: `feature/asia-world-core-x`  
Classification: **BOOTSTRAP — NOT GATE-VERIFIED**  
Evidence target: L2 — Specified (architecture documentation only)

## 1. Purpose and scope

This document defines the shared integration architecture for the ten CORE 1 areas. It establishes module ownership, trust boundaries, canonical contracts, request and event lifecycles, failure semantics, observability, developer controls, testing requirements and staged acceptance criteria.

It is a logical architecture specification. It does not claim that all modules, APIs, schemas, queues, dashboards or runtime controls already exist. Individual module specifications remain authoritative for their internal behavior; this document defines the cross-module integration rules.

## 2. CORE 1 module map and ownership

- **A1 — AI ORCHESTRATOR TECHNOLOGY:** task intake after API normalization, decomposition, planning, workflow execution, model routing, context coordination, output validation coordination and result assembly.
- **A2 — CORE API:** external and internal API contracts, request normalization, API versioning, ingress/egress, authentication handoff and result delivery.
- **A3 — MODULE CONNECT:** module and connector registry, capability declarations, connector lifecycle, adapter contracts and tool discovery.
- **A4 — CORE SECURITY:** identity integration, authentication, authorization enforcement, scopes, secret access mediation, tenant isolation and security decisions.
- **A5 — RESOURCE ENGINE:** resource reservations, quotas, concurrency limits, budgets, usage accounting and capacity allocation.
- **A6 — CORE MONITOR:** telemetry ingestion, health views, traces, metrics, diagnostic signals, SLO measurement and alerting.
- **A7 — DEVELOPER INTERFACE:** developer studio, configuration experience, API/schema explorer, workflow inspection, test execution interface and controlled release interface.
- **A8 — CORE GOVERNANCE:** policy registry, governance rules, approval requirements, exception records, retention policy and audit governance.
- **A9 — CORE DATA ENGINE:** canonical data-object storage, versioning, provenance, classification metadata, lifecycle and authorized retrieval.
- **A10 — CORE EVENT ENGINE:** event envelopes, delivery, subscriptions, ordering scope, retry scheduling, deduplication, dead-letter handling and replay.

### 2.1 Single-authority rule

Each domain object has one authoritative owner. Other modules use that owner's versioned interface. An event is a notification that a change occurred; it is not a second authoritative database. A cache is disposable and must be reconcilable with the owner. A6 observes and reports; it does not silently mutate domain state. A7 requests actions through authorized interfaces; it must not bypass policy gates.

### 2.2 Separation of policy and enforcement

A8 defines and evaluates governance policy. A4 enforces access and action authorization at the point of use. A1 coordinates work but cannot grant itself permissions. A3 declares connector capabilities but cannot authorize their invocation. A5 can deny work for resource constraints but cannot override security decisions.

## 3. End-to-end request lifecycle

1. A client submits a request to A2 with caller credentials or a trusted identity assertion.
2. A2 validates transport, request size, schema version and required envelope fields; it assigns or validates request and correlation identifiers.
3. A4 authenticates the principal and establishes tenant, workspace, actor and scopes. Invalid identity or tenant context is rejected.
4. A8 supplies applicable policy references, jurisdiction, data-residency and approval requirements. A4 evaluates enforcement decisions for the requested operation.
5. A1 classifies and decomposes the task, resolves dependencies and constructs an execution plan.
6. A1 requests context references from A9 under the caller's delegated and bounded permissions.
7. A1 resolves workflow nodes and connector capabilities through A3. Each side-effecting tool action receives a fresh A4 authorization decision.
8. A5 checks quotas, capacity, concurrency, deadline and budget; it may reserve resources or reject/defer work.
9. A1 invokes model and tool operations using versioned contracts. A10 emits lifecycle events; A6 receives telemetry.
10. A1 assembles candidate outputs and sends them to A1.10 Output Validation Engine using the exact artifact hash and intended-use profile.
11. A1.10 returns findings and a hash-bound decision/attestation. Mandatory failed, skipped, not-run or inconclusive checks block release when required by profile.
12. A1 applies approval requirements from A8 and authorization enforcement from A4.
13. A2 delivers only the permitted result and status. A9 persists authorized artifacts and provenance. A10 emits completion/failure events.
14. A6 records operational outcomes, resource usage and SLO measurements. Audit evidence remains available under policy and retention controls.

Cancellation, timeout, retry and recovery are first-class lifecycle transitions, not ad hoc exceptions.

## 4. Canonical cross-module contracts

All contracts are versioned, machine-validatable and covered by compatibility tests. The following are logical canonical contracts; exact JSON Schema files and generated language bindings are implementation deliverables.

### 4.1 Global Request Envelope — A2

Required logical fields:
- request_id, schema_version, received_at;
- tenant_id, workspace_id, actor_id, actor_type;
- operation, input_ref or bounded input payload;
- locale, timezone, jurisdiction;
- data_classification, residency_region;
- requested_scopes, policy_refs;
- trace_id, correlation_id, idempotency_key;
- deadline_at, budget_ref, callback/event preferences.

The envelope must not contain raw credentials, API secrets or unrestricted executable payloads. Large inputs are represented by authorized, integrity-checked references.

### 4.2 Task / Execution Contract — A1

Fields:
- task_id, request_id, parent_task_id;
- task_type, normalized_goal, acceptance_criteria;
- plan_version, execution_id, state, state_version;
- dependency_refs, step_refs, artifact_refs;
- actor and workspace scope;
- deadline, retry_policy_ref, cancellation_state;
- resource_budget_ref, policy_decision_refs;
- started_at, updated_at, completed_at, result_ref.

State changes use optimistic concurrency or an equivalent compare-and-set mechanism. A stale writer must not overwrite a newer execution state.

### 4.3 Context Reference Contract — A1/A9

Fields:
- context_ref_id, object_id, object_version, content_hash;
- owner_id, tenant_id, workspace_id;
- context_type, classification, trust_status, verification_status;
- provenance_refs, permission_ref, purpose_of_use;
- retention_policy_ref, expiry_at, retrieval_timestamp.

A reference does not itself confer read permission. A9 rechecks authorization at retrieval time and records access. Context sharing is explicit, purpose-limited and tenant-isolated.

### 4.4 Workflow Graph / Run Contract — A1

Fields:
- workflow_id, workflow_version, graph_hash;
- node_ids, typed_edges, dependency_constraints;
- trigger_ref, input_schema_ref, output_schema_ref;
- run_id, run_state, node_state_refs;
- concurrency_limit, timeout_policy, retry_policy;
- approval_nodes, compensation_refs, checkpoint_refs;
- created_by, published_by, approval_ref.

Published workflow versions are immutable. A run binds to one exact workflow version and graph hash.

### 4.5 Model Invocation / Route Contract — A1

Fields:
- invocation_id, task_id, route_decision_id;
- model_provider_id, model_id, model_version;
- capability_requirements, selected_region;
- input_artifact_hash, context_refs, prompt_version_ref;
- privacy_mode, data_processing_constraints;
- token_or_compute_budget, timeout, retry_class;
- output_ref, provider_request_ref, usage_record_ref.

The contract must record the actual selected model/version and routing reason. External processing is subject to explicit provider, residency and data-sharing policy. Credentials are retrieved through a secret broker, never embedded in the invocation record.

### 4.6 Tool / Connector Action Contract — A3/A4

Fields:
- action_id, connector_id, connector_version;
- capability_id, operation, input_schema_version;
- actor, tenant, workspace, delegated_scopes;
- authorization_decision_ref, approval_ref;
- idempotency_key, side_effect_class;
- timeout, deadline, retry_class;
- input_hash, output_ref, external_receipt_ref;
- execution_state, audit_ref.

Every side-effecting action requires least-privilege scopes, a current authorization decision, idempotency behavior and an auditable receipt where supported. Destructive or externally visible actions may require explicit human approval. A connector cannot expand its own scopes.

### 4.7 Validation / Evidence / Attestation Contract — A1.10

Fields:
- validation_request_id, validation_run_id;
- subject_id, subject_hash, intended_use;
- profile_id, profile_version, ruleset_version;
- validator_manifest_hash, evidence_refs, findings_ref;
- check totals and result states;
- decision, blocking_findings, warnings;
- approval_ref, attestation_id, issued_at, revocation_state.

Attestation is valid only for the exact subject hash, profile, ruleset and validator manifest. Any material artifact change invalidates the attestation. Weighted scores cannot override mandatory checks.

### 4.8 Event Envelope — A10

Fields:
- event_id, event_type, event_version;
- producer_module, producer_instance;
- aggregate_type, aggregate_id, aggregate_version;
- tenant_id, workspace_id, classification;
- occurred_at, published_at;
- trace_id, correlation_id, causation_id;
- idempotency_key, sequence_number;
- payload_schema_ref, payload or payload_ref;
- retention_class, delivery_constraints.

Events contain the minimum necessary data. Sensitive content is referenced through authorized A9 objects rather than copied into broad event streams.

### 4.9 Resource / Budget Contract — A5

Fields:
- resource_request_id, tenant_id, workspace_id;
- task_id, execution_id, resource_class;
- requested_capacity, maximum_concurrency;
- budget_limit, currency_or_unit, usage_ceiling;
- priority_class, deadline_at;
- reservation_id, reservation_expiry;
- measured_usage, charge_attribution_ref;
- decision, rejection_reason.

Reservations expire safely. Usage is attributed to the initiating tenant, workspace, task and service. Resource exhaustion must not bypass policy or silently create unbounded spend.

### 4.10 Audit / Policy Decision Contract — A4/A8

Fields:
- decision_id, policy_id, policy_version;
- subject_actor, tenant_id, workspace_id;
- requested_action, resource_ref, requested_scopes;
- jurisdiction, classification, residency_region;
- decision: ALLOW, DENY, REQUIRE_APPROVAL or DEFER;
- obligations, reason_codes, evaluated_at, expiry_at;
- policy_input_hash, evaluator_version, audit_ref.

Default-deny applies when required policy is missing, invalid, expired or unavailable. Emergency exceptions are narrowly scoped, time-limited, attributable and auditable.

### 4.11 Error / Recovery Contract — A1/A10

Fields:
- error_id, error_code, category, severity;
- originating_module, operation, retryability;
- request_id, task_id, execution_id, trace_id;
- safe_message, restricted_diagnostic_ref;
- occurred_at, attempt_number, retry_after;
- recovery_action, checkpoint_ref, compensation_ref;
- terminal_state, escalation_ref.

Error payloads must not leak secrets or cross-tenant information. Retryability is explicit; callers must not infer that every failure is safe to retry.

## 5. Shared metadata and identifier rules

Cross-module records use stable opaque identifiers. IDs must not expose personal data or encode secrets. The following metadata is required where relevant:
- schema_name, schema_version, contract_version;
- tenant_id, workspace_id, actor_id and owner_id;
- request_id, task_id, execution_id, event_id;
- trace_id, span_id, correlation_id, causation_id;
- idempotency_key and aggregate sequence/version;
- created_at, updated_at, deadline_at, expires_at;
- locale, timezone, jurisdiction;
- classification, residency_region, provenance_refs;
- permission_scopes, policy_refs and retention_policy_ref.

Timestamps are stored in UTC using a strict interoperable format; local timezone is explicit. Data classification and residency are machine-readable enumerations, not free-text labels. Missing tenant or owner scope is a rejection condition for protected data.

## 6. Synchronous and asynchronous execution

Use synchronous request/response for short, bounded operations where the caller needs an immediate result and the operation fits a declared timeout. Use asynchronous execution for long-running tasks, fan-out, external provider calls, scheduled workflows and operations requiring approval.

An asynchronous acceptance response returns request_id, task_id, state, status resource and event/subscription reference. Acceptance means queued/accepted, not completed. Clients can poll or subscribe to authorized state changes.

### 6.1 Reliability patterns

- **Idempotency:** every retriable state-changing command has a stable idempotency key and documented retention window.
- **Deduplication:** consumers maintain an inbox/deduplication record keyed by event_id or producer-defined idempotency identity.
- **Ordering:** guarantee ordering only within a declared aggregate or partition; do not imply global ordering.
- **Transactional outbox:** persist domain change and outgoing event record atomically where the storage model supports it.
- **Inbox:** record consumed event identity and processing outcome to prevent duplicate side effects.
- **Dead-letter queue:** retain poison messages with safe diagnostics, owner, retry history and controlled redrive.
- **Replay:** replay is authorized, bounded, observable and safe for idempotent consumers; side effects require replay policy.
- **Saga/compensation:** multi-system workflows define compensating actions; compensation is not represented as a guaranteed rollback of an external irreversible action.
- **Backpressure:** consumers expose queue depth and lag; producers receive explicit throttling or deferral.
- **Schema evolution:** event consumers tolerate approved additive changes and reject incompatible versions safely.

## 7. Security, trust boundaries and governance

1. Apply zero-trust authorization at every module boundary; internal network location is not proof of trust.
2. Authenticate service identities and bind them to workload, tenant and environment.
3. Enforce tenant and workspace isolation in storage, cache keys, queues, traces and developer tools.
4. Use least privilege and short-lived delegated scopes for model, connector and tool operations.
5. Keep secrets in a dedicated secret-management boundary; never log or persist raw secrets in contracts.
6. Re-evaluate authorization before sensitive reads and every side-effecting action.
7. Enforce residency, jurisdiction, retention and classification policies before routing data externally.
8. Treat model output, retrieved content, connector responses and event payloads as untrusted input.
9. Require approval for configured high-impact, destructive, financial, legal or externally visible actions.
10. Sign or integrity-protect release attestations and critical audit manifests.
11. Protect audit records from unauthorized alteration and define retention/deletion obligations.
12. Fail closed for missing critical policy, identity, authorization or integrity evidence.
13. Restrict A7 developer capabilities by role and environment; production access must be separately authorized.
14. Do not execute arbitrary code in the orchestration process. Use isolated, resource-limited execution environments where execution is explicitly permitted.

## 8. Failure, timeout and recovery model

Failures use stable machine-readable codes and distinguish:
- invalid input or schema;
- authentication/authorization denial;
- policy or approval requirement;
- resource exhaustion or throttling;
- dependency/provider unavailable;
- timeout or deadline exceeded;
- conflict or stale version;
- integrity/provenance mismatch;
- validation block;
- internal defect;
- cancellation;
- partial completion.

Each operation declares timeout, retry class, maximum attempts, backoff, jitter and terminal conditions. Retries must be bounded and must not repeat non-idempotent side effects. Circuit breakers isolate failing dependencies. Bulkheads prevent one provider or tenant from exhausting shared capacity.

Checkpoint/resume records bind to exact workflow and node versions. Resume rechecks authorization, policy, source freshness and resource availability. Cancellation is cooperative where possible and records which side effects already occurred. Partial results are clearly labeled and cannot be presented as complete. Compensation is attempted only when authorized and defined.

## 9. Observability and operational control

A6 receives structured telemetry from all modules. Minimum telemetry:
- distributed traces with trace/span/correlation identifiers;
- structured logs with tenant-safe redaction;
- request, task and event lifecycle metrics;
- queue depth, consumer lag, retry and dead-letter rates;
- latency p50/p95/p99 by operation and dependency;
- success, failure, cancellation and partial-completion rates;
- resource utilization, budget consumption and cost attribution;
- policy denials, approval delays and security incidents;
- validation outcomes and attestation revocations;
- availability and SLO error-budget consumption.

Telemetry access is itself authorized. Sensitive prompts, private context, credentials and full personal records must not be copied into general logs. Define SLOs per operation class and region only after baselines are measured. Alerts must include severity, owner, runbook and safe diagnostic reference.

## 10. API, event and schema governance

A2 maintains the API contract registry. A10 maintains event schema compatibility and delivery metadata. A9 maintains data-object schema/version and lineage. A8 governs policy schema and approvals. A3 governs connector capability and version declarations.

Every published schema includes owner, version, compatibility policy, lifecycle state, deprecation date and migration guidance. Breaking changes require a new major version and a migration plan. Consumer-driven contract tests and producer compatibility tests run before release. Unknown critical schema versions are rejected or quarantined, never silently coerced.

## 11. Developer Interface and customer configuration

A7 exposes a guided configuration studio. Users can inspect and configure, subject to role:
1. request source and input type;
2. task goal and acceptance criteria;
3. workflow template, nodes and dependencies;
4. model/provider preference and permitted fallback;
5. context sources and sharing permissions;
6. connector/tool selection and action scopes;
7. approval points and human intervention;
8. resource limits, deadlines and budget;
9. data classification, jurisdiction and residency;
10. validation profile and mandatory checks;
11. output format and delivery destination;
12. event notifications and callback behavior;
13. retention and audit visibility;
14. test fixtures, simulation and replay;
15. version, publish and rollback controls.

The studio must show a readable execution graph, module ownership, data movement, permission decisions, cost estimates, current state, errors and validation evidence. It must distinguish configuration simulation from a real run. It must not expose secrets or allow the user interface to bypass backend authorization.

## 12. Test architecture

Required layers:
- schema validation and generated-client tests;
- producer/consumer contract tests;
- module unit tests;
- integration tests for every cross-module boundary;
- end-to-end lifecycle tests;
- authorization, tenant-isolation and residency tests;
- idempotency, duplicate delivery and ordering tests;
- timeout, retry, circuit-breaker and compensation tests;
- queue outage, provider outage and dead-letter tests;
- checkpoint, cancellation and resume tests;
- security, secret leakage and prompt-injection tests;
- migration and backward-compatibility tests;
- load, soak, burst and multi-tenant fairness tests;
- observability and alert correctness tests;
- UI accessibility, localization and role-based tests;
- backup, restore and disaster-recovery tests.

### 12.1 Mandatory adversarial scenarios

1. A request changes tenant identity between ingress and execution.
2. A context reference is valid but belongs to another workspace.
3. A connector attempts an action outside delegated scopes.
4. A replayed event attempts to repeat a payment or destructive action.
5. A consumer crashes after side effect but before acknowledgement.
6. An outbox event is published twice.
7. An event arrives out of aggregate order.
8. An old workflow run resumes against a newer workflow version.
9. A model provider receives data forbidden by residency policy.
10. A missing policy service causes an unsafe default allow.
11. A deadline expires during an external tool action.
12. A retry storm exhausts shared capacity.
13. A compensation action is unavailable or irreversible.
14. A secret appears in a trace, error or developer screen.
15. A user reads a result after their access has been revoked.
16. A schema upgrade breaks an older consumer.
17. A malicious document injects instructions into model context.
18. A validation attestation refers to a different output hash.
19. A dead-letter replay bypasses approval.
20. One tenant monopolizes event partitions or resource pools.
21. A cancellation request arrives during partial completion.
22. A callback URL or event destination attempts unauthorized data exfiltration.
23. An audit record is altered or deleted without an authorized retention action.
24. A monitoring outage hides a failing dependency while work continues.
25. A partial result is incorrectly delivered as complete.

## 13. Performance, scalability and capacity principles

The architecture must scale by measured workload, not by an unsupported user-count claim. Separate stateless ingress/worker capacity from stateful storage, event partitions and model-provider limits. Support horizontal workers, tenant-aware quotas, fair scheduling, backpressure and bounded queues.

Measure at minimum:
- request throughput and p50/p95/p99 latency;
- task completion latency by workflow class;
- event throughput, delivery lag and duplicate rate;
- per-tenant fairness and noisy-neighbor impact;
- recovery time and data-loss window;
- resource cost per completed task;
- capacity headroom and saturation behavior.

Eight billion potential users is a strategic addressable-market ambition, not evidence that the present architecture or infrastructure can serve eight billion concurrent or registered users. Capacity targets require workload models, load tests, regional deployment design and measured cost.

## 14. UNIQ-X differentiation and competitive evidence

The intended differentiators are:
- explicit single-owner boundaries across ten coordinated core areas;
- shared typed contracts with end-to-end provenance;
- policy enforcement at each boundary, not only at ingress;
- hash-bound validation before result release;
- reliable event processing with outbox/inbox, deduplication and controlled replay;
- resumable orchestration with version-bound checkpoints;
- cost, resource and tenant fairness controls integrated into execution;
- customer-visible workflow, permissions, validation and audit evidence;
- local-first operation and optional external services under explicit policy.

These are design objectives, not measured superiority claims. Each competitive claim must be entered in the benchmark register with competitor and version, equivalent workload, metric definition, environment, repetitions, raw results, variance, limitations and independent review. Evidence states: TARGET, HYPOTHESIS, DOCUMENTED, MEASURED, INDEPENDENTLY VERIFIED. No claim that this is the world's best or universally superior is permitted without reproducible evidence.

## 15. Commercial and licensing boundaries

Integration architecture can support separately licensed API capacity, orchestration, connector marketplace, governance/audit, data services, developer studio, event throughput, validation profiles and managed deployment. Pricing is a later commercial decision based on measured operating costs, third-party provider fees, support obligations and customer value.

Every third-party SDK, model, connector, dataset, runtime and transitive dependency requires version, source, license, notices, modification status, distribution obligations and security status. Unknown or incompatible licensing blocks commercial release until resolved. User data, third-party data and original project code must remain distinguishable in provenance records.

## 16. Implementation sequence

1. Freeze module ownership and boundary rules.
2. Define shared identifiers, metadata enumerations and schema registry conventions.
3. Create machine-readable Global Request Envelope and Error/Recovery Contract.
4. Implement A4/A8 policy decision and enforcement integration.
5. Define A9 object references, versioning and access rechecks.
6. Define A3 connector capability and action contracts.
7. Integrate A5 reservation, quota and budget checks.
8. Implement A10 event envelope, outbox/inbox and delivery guarantees.
9. Integrate A1 task, workflow, model route and checkpoint contracts.
10. Integrate A1.10 hash-bound validation and release gate.
11. Connect A6 traces, metrics, alerts and cost attribution.
12. Build A7 role-aware developer configuration and diagnostics.
13. Run contract, integration, adversarial, load and recovery suites.
14. Measure performance and competitive baselines.
15. Release only after CORE 0 quality gate and required security/licensing reviews are operational.

## 17. Acceptance criteria

- [ ] Every A1–A10 module has an explicit owner and prohibited-responsibility list.
- [ ] No domain object has competing authoritative owners.
- [ ] All shared contracts have versioned machine-readable schemas.
- [ ] Every request and execution has traceable identifiers and tenant scope.
- [ ] Authorization is enforced at every protected boundary.
- [ ] Connector actions have scopes, idempotency and audit references.
- [ ] External model routing respects residency and data-sharing policy.
- [ ] Resource reservations, budgets and tenant fairness are enforced.
- [ ] Event delivery has documented ordering, deduplication and replay semantics.
- [ ] Retries cannot silently repeat non-idempotent side effects.
- [ ] Checkpoint and resume bind to immutable workflow versions.
- [ ] Cancellation and partial completion are represented truthfully.
- [ ] Output release requires a valid hash-bound validation decision.
- [ ] A6 telemetry is useful without leaking protected content.
- [ ] A7 cannot bypass backend policy or expose secrets.
- [ ] Schema compatibility and migrations have automated tests.
- [ ] Adversarial scenarios have executable acceptance tests.
- [ ] Load and recovery targets are measured and documented.
- [ ] Dependency provenance and license review are complete before commercial release.
- [ ] Competitive superiority claims have reproducible benchmark evidence.

## 18. Evidence status and limitations

This document is an architecture specification only.
- Design/specification target: L2.
- Runtime implementation: NOT VERIFIED by this document.
- Contract schemas and generated clients: NOT IMPLEMENTED by this document.
- Unit, integration, end-to-end, security and load tests: NOT RUN for this documentation change.
- Security and license audit: NOT RUN for this documentation change.
- Competitive superiority: NOT VERIFIED.
- CORE 0 pre-write gate: not yet operational; this is a bootstrap exception.
- GitHub Actions: not invoked.

A successful documentation write is not a production release, test pass or proof of defect-free behavior.

---
End of shared integration architecture.
