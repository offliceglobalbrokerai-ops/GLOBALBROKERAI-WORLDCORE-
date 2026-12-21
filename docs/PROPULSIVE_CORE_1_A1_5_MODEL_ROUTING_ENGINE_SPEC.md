# CORE 1 — A1.5 MODEL ROUTING ENGINE
**Document ID:** GB-WCX-CORE1-A1.5-SPEC-001  
**Status:** Architecture specification — proposed, not implemented or runtime-verified  
**Branch:** feature/asia-world-core-x  
**Parent:** CORE 1 / A1 AI ORCHESTRATOR TECHNOLOGY  
**Predecessor:** A1.4 Model Selection  
**Successor:** A1.6 Task Orchestration

## 1. Purpose and scope
A1.5 decides where an already classified and prepared AI task is sent. A1.4 selects an eligible model or candidate set; A1.5 applies routing rules to choose the execution destination for this request or task step. Routing must be deterministic where configured, explainable, auditable, policy-constrained, measurable, and safe to fail closed. It must not bypass provider permissions, data residency rules, security policy, budget limits, or user consent.

A1.5 is a control-plane component. It does not itself execute arbitrary code, store provider secrets, make legal decisions, or guarantee provider availability. Provider credentials remain in a dedicated secret-management boundary; routing receives opaque credential references or authorized provider handles only.

## 2. Ten-level functional hierarchy

### A1.5.1 — ROUTING REQUEST INTAKE
**Purpose:** Accept a normalized routing request from A1.4 / the orchestrator.
- Inputs: request_id, task_id, task_type, selected_candidate_ids, required_capabilities, data_classification, jurisdiction, residency_constraints, latency_target, quality_floor, budget_ceiling, user_tier, consent_flags, trace_id.
- Options: single destination; ordered candidate list; route-per-task-step; dry-run evaluation.
- Settings: request schema version, required/optional fields, maximum candidate count, timeout, idempotency key.
- Validation: reject malformed, expired, duplicate non-idempotent, or policy-incomplete requests.
- Output: immutable RoutingRequest plus validation result.
- Errors: ROUTE_INVALID_REQUEST, ROUTE_MISSING_CONSTRAINT, ROUTE_DUPLICATE_REQUEST, ROUTE_INTAKE_TIMEOUT.
- Tests: valid request; missing jurisdiction where required; duplicate idempotency key; oversized candidate list; schema-version mismatch.
- UI: show task, constraints, and routing mode; never expose secrets.

### A1.5.2 — ROUTING POLICY ENGINE
**Purpose:** Apply ordered policy rules before scoring or dispatch.
- Rule dimensions: tenant, user tier, task class, data classification, jurisdiction, provider allow/deny lists, model capability, maintenance state, consent, budget.
- Rule actions: allow; deny; require approval; restrict to local; restrict to approved region; require redaction; cap output; force approved candidate set.
- Settings: policy priority, rule scope, effective period, policy version, conflict strategy, fail-closed/fail-open choice (security-sensitive policies must fail closed).
- Precedence: mandatory security and legal constraints > tenant policy > user configuration > optimization preferences.
- Output: permitted candidate set and explicit rule trace.
- Errors: ROUTE_POLICY_DENIED, ROUTE_POLICY_CONFLICT, ROUTE_POLICY_UNAVAILABLE.
- Tests: deny overrides preference; residency constraint excludes foreign region; expired policy; conflicting rules; unavailable policy store.
- UI: explain which rule allowed or excluded each candidate, without exposing restricted policy internals.

### A1.5.3 — CAPABILITY AND COMPATIBILITY MATCHER
**Purpose:** Verify that a candidate can perform the task and accept its input.
- Capability dimensions: text, structured output, tool calling, image, audio, video, embeddings, context size, streaming, JSON schema, multilingual support.
- Compatibility checks: input modality, output contract, context window, token limits, required tools, API protocol, model lifecycle state.
- Settings: strict or compatible matching; minimum capability versions; permitted transformations; context safety margin.
- Output: compatible candidate set with reason codes.
- Errors: ROUTE_NO_CAPABLE_MODEL, ROUTE_CONTEXT_LIMIT, ROUTE_PROTOCOL_MISMATCH, ROUTE_CAPABILITY_UNKNOWN.
- Tests: unsupported modality; insufficient context; required structured output; unknown capability; compatible fallback.
- UI: show supported/unsupported capabilities and the exact incompatibility reason.

### A1.5.4 — PRIORITY AND PREFERENCE ROUTER
**Purpose:** Apply customer- and application-defined preferences to the eligible candidate set.
- Strategies: fixed priority list; preferred provider; preferred region; local-first; quality-first; latency-first; cost-first; balanced; weighted custom policy.
- Settings: priority order, weight values, minimum quality, maximum latency, preferred provider, local preference, tie-breaker.
- Rules: preferences cannot override mandatory security, residency, consent, or budget restrictions.
- Output: ranked candidate list and ranking explanation.
- Errors: ROUTE_NO_PREFERENCE_MATCH, ROUTE_INVALID_WEIGHT, ROUTE_TIE_UNRESOLVED.
- Tests: stable ordering; equal-score tie; preference conflicts with policy; invalid weight totals; local-first behavior.
- UI: interactive strategy selector with a plain-language explanation and preview of ranking changes.

### A1.5.5 — DYNAMIC ROUTING SCORER
**Purpose:** Rank eligible candidates using measured and configured signals.
- Signals: observed latency, availability, error rate, quality evaluation, estimated cost, queue depth, capability fit, regional distance where legally permitted.
- Scoring: configurable normalized weights; hard constraints remain filters, never merely score penalties.
- Settings: weights, sample window, minimum sample count, confidence threshold, stale-metric limit, cold-start strategy.
- Safeguards: do not infer quality from provider brand; mark missing/stale metrics; avoid oscillation using hysteresis.
- Output: score, confidence, contributing signals, timestamp, metric freshness.
- Errors: ROUTE_METRICS_STALE, ROUTE_SCORE_UNAVAILABLE, ROUTE_CONFIDENCE_LOW.
- Tests: stale metrics; missing signal; deterministic scoring; weight boundary; score stability under small metric changes.
- UI: show score breakdown and confidence, not an unexplained single number.

### A1.5.6 — REGION AND DATA-RESIDENCY ROUTER
**Purpose:** Select an allowed processing region consistent with data and tenant requirements.
- Inputs: data classification, jurisdiction, contractual residency, provider region availability, transfer permissions.
- Options: local-only; approved-country list; approved-region list; provider-managed region only when explicitly permitted.
- Settings: allowed regions, prohibited regions, transfer approval requirement, residency policy version, region fallback behavior.
- Rule: if no compliant region exists, stop routing and return a clear policy outcome; never silently route elsewhere.
- Output: region-constrained destination candidates and residency decision record.
- Errors: ROUTE_NO_COMPLIANT_REGION, ROUTE_TRANSFER_NOT_AUTHORIZED, ROUTE_REGION_UNKNOWN.
- Tests: allowed region; prohibited transfer; unknown provider region; no compliant fallback; policy change during request.
- UI: show region choices and compliance status; do not make unsupported legal-compliance claims.

### A1.5.7 — LOAD, CAPACITY AND HEALTH ROUTER
**Purpose:** Avoid unhealthy or saturated destinations using current operational signals.
- Signals: health state, queue depth, concurrency, rate-limit headroom, circuit-breaker state, maintenance window.
- Options: least-loaded; healthy-first; queue-aware; concurrency-aware; provider-specific capacity rules.
- Settings: health TTL, saturation threshold, queue limit, circuit-breaker thresholds, cooldown, probe policy.
- Output: available destinations with capacity reservations or advisory capacity state.
- Errors: ROUTE_ALL_DESTINATIONS_UNHEALTHY, ROUTE_CAPACITY_EXHAUSTED, ROUTE_RATE_LIMITED.
- Tests: unhealthy candidate excluded; stale health signal; saturated queue; circuit breaker open/half-open; recovery.
- UI: display healthy/degraded/unavailable status and safe alternatives.

### A1.5.8 — FAILOVER, RETRY AND CIRCUIT-BREAKER ROUTER
**Purpose:** Recover from transient destination failures without uncontrolled retries or policy bypass.
- Retry classes: connection failure, timeout, rate limit, transient provider error; do not retry permanent validation, authorization, policy-denial, or unsafe-output failures automatically.
- Strategies: next eligible candidate; bounded retry; exponential backoff with jitter; circuit breaker; controlled re-entry.
- Settings: max attempts, total deadline, retryable error map, backoff bounds, breaker thresholds, fallback order, duplicate-execution protection.
- Guarantees: preserve request idempotency; respect total budget and deadline; re-run policy and residency checks for every fallback.
- Errors: ROUTE_RETRY_EXHAUSTED, ROUTE_CIRCUIT_OPEN, ROUTE_DEADLINE_EXCEEDED, ROUTE_DUPLICATE_EXECUTION_RISK.
- Tests: transient failure; permanent failure no retry; retry budget; fallback denied by residency; breaker recovery; idempotency under timeout.
- UI: show retry history and fallback reason; allow policy-authorized manual retry.

### A1.5.9 — COST, BUDGET AND SLA ROUTER
**Purpose:** Ensure routing respects configured spend and service objectives.
- Cost inputs: provider/model price catalog version, token estimates, tool charges, regional multipliers where applicable, internal usage limits.
- Objectives: per-request budget, tenant quota, monthly cap, latency target, quality floor, priority class.
- Settings: hard/soft budget, warning threshold, reserve margin, quota period, SLA profile, cost-estimate confidence.
- Rules: hard budget stops dispatch; soft budget may rank cheaper candidates; unknown pricing is flagged and requires configured policy.
- Output: estimated cost range, budget reservation result, SLA target and chosen trade-off.
- Errors: ROUTE_BUDGET_EXCEEDED, ROUTE_QUOTA_EXCEEDED, ROUTE_PRICE_UNKNOWN, ROUTE_SLA_UNSATISFIABLE.
- Tests: hard cap; soft cap ranking; unknown price; concurrent budget reservation; quota rollover.
- UI: display estimate and uncertainty; final billing is reconciled from measured usage, not the estimate.

### A1.5.10 — ROUTE DECISION, TRACE AND FEEDBACK
**Purpose:** Produce the final route decision and a traceable record for monitoring and future tuning.
- Decision fields: route_id, request_id, destination_id, model_id, region, policy_version, strategy, score breakdown, exclusion reasons, fallback chain, budget decision, decision timestamp, trace_id.
- Modes: preview/dry-run; automatic dispatch authorization; human approval; pinned route for controlled testing.
- Feedback: latency, outcome, error class, measured usage, quality evaluation, user correction, provider health.
- Settings: trace retention policy, sampling, audit level, feedback schema version, experiment assignment, route pin expiry.
- Privacy: minimize payload logging; never log secrets; redact or hash sensitive identifiers; obey retention policy.
- Errors: ROUTE_DECISION_INCOMPLETE, ROUTE_AUDIT_WRITE_FAILED, ROUTE_FEEDBACK_INVALID.
- Tests: complete decision record; audit failure handling; no secret leakage; feedback schema validation; dry-run causes no dispatch.
- UI: final explanation, chosen destination, alternatives, cost estimate, region, policy result, and route history.

## 3. Shared data contracts
All inter-level messages are versioned and validated. Core records:
- RoutingRequest: normalized request and constraints.
- RoutingPolicySnapshot: immutable policy version used for a decision.
- RouteCandidate: provider/model/region reference plus capability and health metadata.
- RouteEvaluation: eligibility, score, confidence, and reason codes.
- RouteDecision: selected destination and auditable decision metadata.
- RouteAttempt: one dispatch attempt, outcome, timestamps, and retry classification.
- RouteFeedback: measured performance and quality signals.

Identifiers are opaque stable IDs, not display names. Timestamps use UTC ISO 8601. Monetary values include currency, unit, catalog version, and whether estimated or measured. Every contract includes schema_version and correlation identifiers.

## 4. Interaction and dependency map
A1.4 Model Selection supplies candidate models and selection constraints. A1.5.1 accepts the normalized request. A1.5.2 applies policy. A1.5.3 filters capability. A1.5.4 and A1.5.5 rank candidates. A1.5.6 enforces residency. A1.5.7 checks health/capacity. A1.5.8 governs recovery. A1.5.9 enforces budget/SLA. A1.5.10 emits the decision to A1.6 Task Orchestration and telemetry.

Mandatory policy checks must be re-evaluated immediately before dispatch and on every fallback. A1.5 must not execute a task itself.

## 5. Customer-facing click path
CORE 1 → A1 AI ORCHESTRATOR TECHNOLOGY → A1.5 MODEL ROUTING ENGINE → select one of ten levels → configure strategy and constraints → preview eligible destinations → inspect explanation → save configuration.
Each level must open a dedicated detail view with description, options, parameter definitions, defaults, validation, dependencies, error explanations, test status, and pricing classification.

## 6. Permissions and security
- Viewer: inspect routing configuration and decision explanations.
- Configurator: propose or edit non-protected preferences.
- Policy administrator: manage approved routing policies and regions.
- Operator: inspect health and perform authorized recovery actions.
- Auditor: read immutable decision and policy history.
- Secret access is not granted by any A1.5 role; credentials remain outside this component.
All privileged changes require actor identity, authorization check, versioning, and audit record.

## 7. Observability and operational requirements
Metrics: route decision latency, eligible-candidate count, policy-denial count, fallback rate, retry count, circuit-breaker state, budget rejection count, region rejection count, provider health, decision confidence.
Logs must be structured, correlated, redacted, and bounded by retention settings. Alerts must distinguish policy blocks from infrastructure failures.

## 8. Pricing model fields (not a published price list)
A1.5 configuration may be priced as part of a CORE 1 license or as an optional advanced routing module. Track separately:
- one-time configuration/license fee;
- recurring subscription tier;
- usage-based routing/telemetry consumption;
- optional managed operations.
No monetary amount is asserted in this specification. Actual prices require a separately approved catalog and cost model.

## 9. Acceptance criteria
1. Every one of the ten levels has a dedicated navigable configuration view.
2. Hard security, consent, residency, and budget constraints cannot be overridden by preferences or scores.
3. Every route decision includes a reproducible explanation and policy version.
4. Every fallback re-runs eligibility and mandatory policy checks.
5. Retries are bounded by attempt count, deadline, and budget.
6. Secrets and sensitive payloads are absent from ordinary logs.
7. Dry-run never dispatches a provider request.
8. Unknown or stale signals are explicitly represented.
9. Automated tests cover normal, boundary, failure, security, and recovery paths.
10. UI distinguishes specification, implementation, and verified test status.

## 10. Implementation status
**Specification authored. Implementation status: NOT IMPLEMENTED / NOT VERIFIED by this document.** No production routing, provider connection, pricing, automated test run, or deployment is claimed. Implementation must be delivered in small reviewable changes and tested locally; do not add GitHub Actions.

## 11. Change control
Changes to schemas, policy precedence, retry semantics, residency behavior, or budget enforcement require versioned review and regression tests. Backward compatibility must be documented. This file is the canonical A1.5 architecture specification unless superseded by an approved version.
