# CORE 1 — A1.6 TASK ORCHESTRATION ENGINE
**Document ID:** GB-WCX-CORE1-A1.6-SPEC-001  
**Status:** Architecture specification — proposed, not implemented or runtime-verified  
**Branch:** feature/asia-world-core-x  
**Parent:** CORE 1 / A1 AI ORCHESTRATOR TECHNOLOGY  
**Predecessor:** A1.5 Model Routing Engine  
**Successor:** A1.7 Prompt Management (subject to the approved A1 hierarchy)

## 1. Purpose and boundary
A1.6 coordinates the lifecycle of a multi-step AI task after A1.5 has produced an authorized route decision. It converts a task plan into controlled execution steps, tracks dependencies and state, coordinates sequential or parallel work, handles bounded recovery, validates step completion, and assembles the final task result.

A1.6 is an orchestration control plane. It does not choose an unauthorized provider, override A1.5 policy or residency decisions, store provider secrets, execute arbitrary host commands, or independently declare legal/financial decisions. Any provider dispatch must use the authorized route decision and re-check mandatory constraints immediately before dispatch. Tool execution must use separately permissioned, allow-listed tool adapters.

## 2. Ten-level functional hierarchy

### A1.6.1 — TASK INTAKE AND NORMALIZATION
**Purpose:** Accept a task from the orchestrator and convert it into a validated, versioned orchestration request.
- Inputs: task_id, request_id, task_type, user_intent, normalized_input_ref, constraints, deadline, budget_ref, route_decision_ref, required_output_contract, correlation_id.
- Options: single-step task; multi-step task; continuation; resume; dry-run.
- Settings: schema version, maximum input size, required metadata, idempotency key, intake timeout.
- Validation: ensure the route decision is present and valid; verify task state and authorization context; reject malformed or expired requests.
- Output: immutable OrchestrationRequest and intake validation report.
- Errors: ORCH_INVALID_REQUEST, ORCH_ROUTE_MISSING, ORCH_REQUEST_EXPIRED, ORCH_DUPLICATE_TASK.
- Tests: valid intake; missing route; expired deadline; duplicate idempotency key; unsupported schema version.
- UI: display task identity, requested outcome, deadline, and execution mode.

### A1.6.2 — TASK DECOMPOSITION ENGINE
**Purpose:** Break a complex task into bounded, explicit work units with clear completion conditions.
- Decomposition modes: predefined workflow; rule-based decomposition; model-proposed plan requiring validation; user-approved plan.
- Step fields: step_id, purpose, input references, expected output, dependency IDs, required capabilities, risk class, timeout, retry policy reference.
- Settings: maximum step count, maximum nesting depth, decomposition confidence threshold, approval threshold, allowed step types.
- Safeguards: reject cycles, unbounded recursion, hidden side effects, and steps without acceptance criteria; require approval for configured high-impact steps.
- Output: versioned TaskPlan and plan validation report.
- Errors: ORCH_PLAN_EMPTY, ORCH_PLAN_TOO_LARGE, ORCH_PLAN_CYCLE, ORCH_STEP_UNBOUNDED, ORCH_APPROVAL_REQUIRED.
- Tests: valid plan; cyclic dependency; excessive depth; missing completion condition; high-impact step requiring approval.
- UI: editable task tree with purpose, inputs, outputs, dependencies, and approval markers.

### A1.6.3 — WORKFLOW GRAPH AND DEPENDENCY MANAGER
**Purpose:** Represent task steps as a directed acyclic workflow graph and determine which steps are eligible to run.
- Dependency types: required predecessor; optional predecessor; data dependency; approval gate; conditional branch.
- Settings: dependency policy, branch conditions, maximum graph size, graph version, deadlock timeout.
- Rules: a step cannot start until required dependencies are complete and its authorization conditions are satisfied.
- Output: validated workflow graph and ready-step queue.
- Errors: ORCH_DEPENDENCY_UNSATISFIED, ORCH_GRAPH_INVALID, ORCH_DEADLOCK, ORCH_BRANCH_UNRESOLVED.
- Tests: linear chain; independent branches; missing predecessor; cycle rejection; unresolved conditional branch.
- UI: interactive workflow graph showing blocked, ready, running, completed, and failed steps.

### A1.6.4 — EXECUTION SCHEDULER
**Purpose:** Decide when eligible steps should start and allocate orchestration capacity.
- Scheduling modes: sequential; priority queue; deadline-aware; dependency-ready; controlled parallel execution.
- Settings: global concurrency limit, per-tenant concurrency, per-task concurrency, queue priority, fairness policy, execution window.
- Constraints: scheduling cannot exceed route authorization, budget reservation, tool permissions, or task deadline.
- Output: scheduled step events and resource reservation references.
- Errors: ORCH_QUEUE_FULL, ORCH_CAPACITY_LIMIT, ORCH_DEADLINE_UNREACHABLE, ORCH_SCHEDULER_UNAVAILABLE.
- Tests: priority ordering; tenant isolation; concurrency cap; deadline rejection; fair scheduling under load.
- UI: queue position, planned start, priority, capacity usage, and scheduling reason.

### A1.6.5 — PARALLEL EXECUTION COORDINATOR
**Purpose:** Run independent workflow steps concurrently while preserving data isolation and deterministic aggregation rules.
- Modes: bounded parallel branches; fan-out/fan-in; map over approved input collections; independent specialist tasks.
- Settings: maximum parallel branches, batch size, per-branch timeout, join condition, partial-result policy.
- Safeguards: parallel work must use distinct scoped execution contexts; shared writes require explicit coordination; no implicit race-prone mutation.
- Output: branch execution records and join-ready state.
- Errors: ORCH_PARALLEL_LIMIT, ORCH_BRANCH_FAILED, ORCH_JOIN_INCOMPLETE, ORCH_CONCURRENT_WRITE_CONFLICT.
- Tests: independent branches; one branch failure; timeout; duplicate branch result; conflicting writes.
- UI: branch timeline, live branch status, partial results, and join conditions.

### A1.6.6 — CONTEXT AND ARTIFACT HANDOFF
**Purpose:** Pass only the required, authorized context and outputs between task steps.
- Handoff types: structured result; artifact reference; summarized context; approved state snapshot; explicit user-provided data.
- Settings: context budget, artifact size limit, redaction profile, retention period, provenance requirement, schema compatibility mode.
- Rules: pass references rather than copying large payloads; preserve source and version metadata; redact according to classification; never pass credentials or unrestricted secrets.
- Output: versioned StepInputBundle and StepOutputManifest.
- Errors: ORCH_CONTEXT_LIMIT, ORCH_ARTIFACT_MISSING, ORCH_SCHEMA_MISMATCH, ORCH_REDACTION_FAILED.
- Tests: valid artifact handoff; missing artifact; incompatible schema; sensitive field redaction; context size limit.
- UI: inspect handoff fields, source, version, and redaction status with protected values masked.

### A1.6.7 — TOOL AND ACTION COORDINATOR
**Purpose:** Coordinate approved external tools and internal services required by task steps.
- Tool categories: read-only retrieval; structured transformation; document generation; approved business-system actions; user-confirmed external side effects.
- Settings: allow-listed tool IDs, permission scopes, per-tool timeout, rate limit, approval requirement, idempotency behavior.
- Rules: no arbitrary shell or code execution; no unapproved network destination; side effects require explicit permission and, where configured, user confirmation. Tool results are treated as untrusted data.
- Output: ToolInvocation record, sanitized result reference, and side-effect status.
- Errors: ORCH_TOOL_NOT_ALLOWED, ORCH_TOOL_PERMISSION_DENIED, ORCH_TOOL_TIMEOUT, ORCH_TOOL_RESULT_UNTRUSTED, ORCH_CONFIRMATION_REQUIRED.
- Tests: allowed read; denied tool; missing scope; confirmation gate; duplicate side-effect prevention; prompt-injection-like tool output treated as data.
- UI: show tool name, requested action, permissions, confirmation status, and result summary.

### A1.6.8 — STATE, CHECKPOINT AND RESUME MANAGER
**Purpose:** Persist orchestration progress so eligible tasks can be monitored, paused, recovered, or resumed safely.
- States: created, validated, planned, queued, running, waiting_approval, paused, partially_completed, completed, failed, cancelled, expired.
- Settings: checkpoint frequency, state retention, resume window, pause policy, cancellation behavior, snapshot version.
- Rules: state transitions are explicit; resume revalidates permissions, policies, route eligibility, deadlines, and budget; never blindly repeat a completed side effect.
- Output: versioned TaskStateSnapshot and resume eligibility result.
- Errors: ORCH_INVALID_STATE_TRANSITION, ORCH_CHECKPOINT_FAILED, ORCH_RESUME_EXPIRED, ORCH_RESUME_REAUTH_REQUIRED.
- Tests: valid pause/resume; invalid transition; stale checkpoint; permission revoked before resume; side-effect deduplication.
- UI: timeline, current state, checkpoint history, pause/resume/cancel controls subject to permissions.

### A1.6.9 — FAILURE, COMPENSATION AND RECOVERY MANAGER
**Purpose:** Handle failed steps and partial workflows without losing state or creating uncontrolled side effects.
- Recovery modes: retry through A1.5; alternate approved step; request user input; pause for approval; terminate safely; run explicitly defined compensating action.
- Settings: retry policy reference, recovery budget, maximum recovery depth, compensation map, escalation target, terminal-state policy.
- Rules: compensation is not assumed to undo an action; each compensation must be explicitly defined, authorized, idempotent where possible, and auditable. Re-routing must pass A1.5 checks again.
- Output: RecoveryPlan, recovery event history, and final partial/completed status.
- Errors: ORCH_RECOVERY_EXHAUSTED, ORCH_COMPENSATION_UNAVAILABLE, ORCH_RETRY_NOT_ALLOWED, ORCH_PARTIAL_RESULT.
- Tests: transient step error; permanent failure; retry budget exhaustion; compensation denied; recovery after permission revocation.
- UI: explain failed step, impact, available recovery paths, and required user approval.

### A1.6.10 — RESULT ASSEMBLY, COMPLETION AND AUDIT
**Purpose:** Verify that required steps are complete, assemble outputs, and produce a traceable task result.
- Completion modes: all required steps complete; approved partial completion; user-approved alternative output.
- Settings: output schema, completeness threshold, merge strategy, provenance depth, final validation rules, audit retention.
- Output: TaskResult, artifact manifest, completion report, step trace, cost/usage summary, and unresolved limitations.
- Rules: never label a task complete when required steps are missing; preserve provenance; distinguish generated, verified, and user-approved outputs; redact sensitive information.
- Errors: ORCH_RESULT_INCOMPLETE, ORCH_OUTPUT_SCHEMA_INVALID, ORCH_PROVENANCE_MISSING, ORCH_AUDIT_WRITE_FAILED.
- Tests: complete workflow; required step missing; output schema failure; provenance preservation; partial result clearly labeled.
- UI: final result, artifact list, completion status, provenance, usage estimate/actuals where available, and unresolved issues.

## 3. Shared data contracts
All inter-level messages are versioned, validated, and correlated. Core records:
- OrchestrationRequest: normalized task request and constraints.
- TaskPlan: versioned steps, dependencies, and acceptance conditions.
- WorkflowGraph: dependency graph and branch conditions.
- StepExecution: step state, route reference, timestamps, and outcome.
- StepInputBundle: authorized context and artifact references.
- StepOutputManifest: output references, schemas, provenance, and classification.
- ToolInvocation: approved tool/action request and result status.
- TaskStateSnapshot: resumable orchestration state.
- RecoveryPlan: bounded and permission-checked recovery actions.
- TaskResult: assembled output, completion status, provenance, and audit references.

Identifiers are opaque stable IDs. Timestamps use UTC ISO 8601. Monetary values include currency, unit, source catalog version, and estimated/measured status. Every contract includes schema_version and correlation identifiers. Large artifacts are passed by controlled references, not embedded indiscriminately.

## 4. Interaction and dependency map
A1.5 provides a route decision and candidate authorization context. A1.6.1 validates the task intake. A1.6.2 decomposes it into steps. A1.6.3 validates dependencies. A1.6.4 schedules ready work. A1.6.5 coordinates parallel branches. A1.6.6 controls context and artifact handoff. A1.6.7 invokes approved tools. A1.6.8 manages state and checkpoints. A1.6.9 manages failure and recovery. A1.6.10 validates and assembles the result for the next orchestrator stage.

A1.6 must not bypass A1.5 for provider routing. Any route change, retry, or fallback must be authorized again. Tool actions must use explicit allow-lists and permission scopes.

## 5. Customer-facing click path
CORE 1 → A1 AI ORCHESTRATOR TECHNOLOGY → A1.6 TASK ORCHESTRATION ENGINE → select one of ten levels → inspect purpose and dependencies → configure options and limits → preview workflow → validate → save configuration.
Every level must open a dedicated view with description, available options, parameter definitions, defaults, validation, dependencies, errors, test status, and pricing classification. Interactive graph nodes and controls must perform real state changes; decorative controls are not acceptable.

## 6. Permissions and security
- Viewer: inspect plans, states, and results.
- Workflow designer: create and edit plans within permitted step types.
- Operator: pause, resume, cancel, or recover authorized tasks.
- Tool administrator: manage allow-listed tool definitions and scopes.
- Policy administrator: manage protected limits and approval rules.
- Auditor: read immutable execution and change history.
No role receives provider secrets by virtue of A1.6 access. Privileged changes require actor identity, authorization, versioning, and audit records. User confirmation must be explicit for configured external side effects.

## 7. Observability and operational requirements
Metrics: intake validation failures, plan size, dependency wait time, queue delay, active concurrency, branch success rate, tool invocation outcomes, checkpoint failures, resume success, recovery rate, partial completion rate, end-to-end duration, and measured usage where available.
Events must include task_id, step_id, correlation_id, schema version, and timestamps. Logs must be structured, redacted, and bounded by retention settings. Never log secrets or unrestricted sensitive payloads.

## 8. Pricing model fields (not a published price list)
A1.6 may be included in a CORE 1 license or offered as an advanced orchestration capability. Track separately:
- one-time configuration/license fee;
- recurring subscription tier;
- usage-based task/step execution or orchestration consumption;
- optional managed workflow operations.
No monetary amount is asserted here. Actual prices require an approved catalog, measured operating costs, and defined usage units. Do not double-charge provider model usage already billed elsewhere.

## 9. Acceptance criteria
1. All ten levels have dedicated, navigable configuration views.
2. Task plans have bounded size, explicit acceptance criteria, and validated dependencies.
3. No dependency cycle or unbounded recursive plan can execute.
4. Scheduling respects tenant, task, deadline, route, and budget limits.
5. Parallel execution is bounded and isolates execution context.
6. Context handoff preserves provenance and applies classification-based redaction.
7. Tool calls use allow-listed adapters and explicit scopes; side effects require configured confirmation.
8. Checkpoint/resume revalidates permissions and prevents duplicate side effects.
9. Recovery is bounded, auditable, and cannot bypass A1.5 or security policy.
10. Final results accurately distinguish complete, partial, failed, and user-approved states.
11. Automated tests cover normal, boundary, failure, security, and recovery paths.
12. UI distinguishes specification, implementation, and verified test status.

## 10. Implementation status
**Specification authored. Implementation status: NOT IMPLEMENTED / NOT VERIFIED by this document.** No production orchestration, tool integration, persistent state implementation, pricing, automated test run, or deployment is claimed. Implementation must be delivered in small reviewable changes and tested locally. Do not add GitHub Actions.

## 11. Change control
Changes to task schemas, decomposition limits, dependency semantics, tool permissions, side-effect confirmation, checkpoint/resume behavior, or compensation rules require versioned review and regression tests. Backward compatibility and migration behavior must be documented. This file is the canonical A1.6 architecture specification unless superseded by an approved version.
