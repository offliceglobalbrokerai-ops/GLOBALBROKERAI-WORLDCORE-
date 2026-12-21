# CORE 1 — A1.7 PROMPT MANAGEMENT ENGINE
Status: Architecture specification (not implementation)
Branch: feature/asia-world-core-x
Parent: A1.6 Task Orchestration Engine
Depends on: A1.1 Orchestrator foundation; A1.2 Model Registry; A1.3 External AI Models; A1.4 Model Selection; A1.5 Model Routing; A1.6 Task Orchestration
Scope: prompt lifecycle, composition, policy enforcement, testing, delivery and audit.

## 1. Purpose and boundaries
A1.7 manages the structured instructions supplied to models and agents. It turns approved prompt components, task parameters and permitted context into a versioned execution package. It does not choose the model or route (A1.4/A1.5), schedule workflows (A1.6), grant permissions, make legal decisions, or treat prompt text as executable code. Security and authorization remain enforced by the relevant CORE services.

## 2. Functional levels

### A1.7.1 — Prompt Intake and Normalization
Purpose: accept prompt requests from UI, API and orchestration agents and normalize them into a canonical request.
Inputs: request ID, tenant/workspace, actor and role references, task ID, locale, prompt intent, content segments, requested template/version and correlation ID.
Outputs: normalized PromptRequest, validation report and intake trace.
Options: text or structured segments; locale detection; explicit versus inferred intent; strict schema mode; size limits; duplicate-request handling.
Settings: accepted content types, maximum size, required metadata, normalization profile, language policy and retention class.
Errors: missing intent, malformed payload, unsupported locale, oversized content, duplicate ID and invalid caller.
Tests: schema validation, normalization determinism, Unicode, locale fallback, oversized input and replay/idempotency.
UI: intake preview, field-level validation, source indicator and normalized request preview.

### A1.7.2 — Prompt Template Registry
Purpose: store and discover reusable, governed prompt templates and components.
Inputs: template ID, owner, purpose, supported task types, locale, version, tags, variables, approval state and content.
Outputs: template metadata, immutable version reference and search results.
Options: global, tenant and workspace scope; template categories; localization; draft/review/published/retired lifecycle; inheritance only through explicit references.
Settings: visibility, ownership, required reviewers, allowed scopes, deprecation policy and retention.
Errors: duplicate ID, missing owner, invalid variable declaration, unavailable version and unauthorized publication.
Tests: access isolation, search/filter, version immutability, lifecycle transitions and localization lookup.
UI: searchable catalog, template detail, version history, preview and review status.

### A1.7.3 — Prompt Composition Engine
Purpose: compose instruction packages from ordered, typed components without silently changing their authority.
Inputs: selected template versions, system/developer/user/task segments, composition rules and component references.
Outputs: ordered PromptPackage, component manifest, composition hash and validation result.
Options: reusable blocks, conditional sections, explicit precedence, locale variants and deterministic assembly.
Settings: allowed component types, ordering rules, maximum assembled size, conflict handling and required sections.
Errors: conflicting instructions, missing component, circular reference, unsupported component and size overflow.
Tests: deterministic composition, precedence, circular dependency rejection, missing blocks and hash stability.
UI: layered composition tree, drag/reorder where permitted, source labels, conflict warnings and final assembled preview.

### A1.7.4 — Prompt Variable and Parameter Resolver
Purpose: resolve declared variables and validated task parameters before execution.
Inputs: variable schema, approved values, task parameters, defaults and source metadata.
Outputs: resolved variable map, unresolved-variable report and redacted preview.
Options: required/optional variables, typed values, enumerations, bounded numeric values, safe defaults and locale formatting.
Settings: schema version, missing-value policy, allowed sources, validation constraints and sensitive-field handling.
Errors: unresolved required variable, type mismatch, out-of-range value, disallowed source and unsafe interpolation.
Tests: type/boundary checks, missing values, injection-resistant interpolation, secret redaction and default handling.
UI: variable form, source attribution, validation feedback and masked sensitive values.

### A1.7.5 — Context Injection Controller
Purpose: decide which contextual records may be included in a prompt, using explicit scope and permission checks.
Inputs: context references, purpose, actor/tenant scope, data classifications, consent/permission decisions and token budget.
Outputs: approved context manifest, excluded-item reasons and bounded context package.
Options: allowlist-based sources, relevance ranking, recency filters, summarization references and per-source limits.
Settings: permitted sources, classification ceiling, retention rules, token budget and redaction profile.
Errors: denied source, expired permission, cross-tenant reference, unclassified data and budget exceeded.
Tests: tenant isolation, permission expiry, classification filtering, redaction, budget enforcement and exclusion audit.
UI: context-source selector, inclusion/exclusion reasons, sensitivity labels and token estimate.
Rule: context availability never implies authorization; the controller must fail closed when permission cannot be established.

### A1.7.6 — Prompt Policy and Safety Guard
Purpose: validate the composed package against applicable system policies, tenant rules and execution constraints.
Inputs: PromptPackage, policy references, actor permissions, task category and destination model capabilities.
Outputs: allow, deny or review-required decision with reason codes and policy version.
Options: deterministic rules, content classification, required human review, policy bundles and explicit exception workflow.
Settings: policy set, severity thresholds, review roles, fail-closed behavior and exception expiry.
Errors: policy unavailable, ambiguous classification, prohibited content, unauthorized override and stale policy.
Tests: allow/deny cases, policy version pinning, fail-closed behavior, override authorization and audit completeness.
UI: policy result, human-readable reason, review queue and controlled exception request.
Rule: a prompt cannot elevate its own authority or override platform security controls.

### A1.7.7 — Prompt Version and Change Manager
Purpose: preserve reproducible, immutable prompt versions and controlled changes.
Inputs: template/component changes, author, change reason, parent version and review decision.
Outputs: immutable version, diff, approval record and rollback reference.
Options: semantic versioning, draft branches, review gates, deprecation and rollback to a prior approved version.
Settings: version scheme, required approvals, protected scopes, retention and release policy.
Errors: concurrent update, missing change reason, unapproved release and invalid rollback target.
Tests: immutable history, diff accuracy, concurrent update conflict, approval enforcement and rollback integrity.
UI: version timeline, side-by-side diff, change rationale and publish/rollback controls.

### A1.7.8 — Prompt Testing and Evaluation Engine
Purpose: evaluate prompt versions against test cases before release and monitor quality after release.
Inputs: prompt version, benchmark cases, expected properties, evaluation rubric and permitted test model/environment.
Outputs: test report, metric set, regression comparison and pass/fail/review recommendation.
Options: unit-style cases, adversarial cases, multilingual cases, regression suites, human scoring and model-assisted scoring.
Settings: suite selection, thresholds, sample size, evaluator version, privacy controls and test budget.
Errors: incomplete suite, evaluator unavailable, nondeterministic result outside tolerance and benchmark data access denied.
Tests: repeatability bands, regression detection, multilingual coverage, evaluator calibration and report integrity.
UI: test-run configuration, case results, score trends, failed-case detail and release gate.
Rule: evaluation scores are evidence, not proof of correctness or safety.

### A1.7.9 — Prompt Optimization Engine
Purpose: propose measurable prompt improvements without silently replacing approved production versions.
Inputs: approved baseline, evaluation results, latency/cost/quality metrics and optimization constraints.
Outputs: candidate variants, change explanation, comparative report and recommendation.
Options: shorten/clarify instructions, reduce redundant context, propose structured output constraints and generate controlled variants.
Settings: optimization objective weights, maximum change scope, test budget and human approval requirement.
Errors: insufficient evidence, metric conflict, quality regression, cost ceiling exceeded and unsupported transformation.
Tests: baseline preservation, quality non-regression thresholds, cost comparison, reproducibility and approval gate.
UI: candidate comparison, trade-off explanation, accept/reject controls and test-before-publish workflow.
Rule: optimization is advisory; no automatic production replacement without policy-compliant approval.

### A1.7.10 — Prompt Delivery, Trace and Audit
Purpose: deliver the approved package to the orchestrator and create a traceable record of what was used.
Inputs: approved PromptPackage, policy decision, template/version IDs, task and correlation IDs.
Outputs: delivery envelope, package hash, trace event and audit metadata.
Options: synchronous handoff, retry-safe delivery, redacted audit, trace correlation and delivery acknowledgement.
Settings: destination contract, timeout, retry policy, audit retention, redaction and trace sampling.
Errors: approval missing, stale package, destination unavailable, hash mismatch and audit-write failure.
Tests: exact package delivery, hash verification, retry/idempotency, trace correlation and audit-failure handling.
UI: delivery status, package/version references, trace timeline and redacted audit detail.

## 3. Shared data contracts
- PromptRequest: request_id, tenant_id, workspace_id, actor_ref, task_id, intent, locale, segments[], template_ref, parameters_ref, context_refs[], correlation_id.
- PromptTemplateVersion: template_id, version, scope, owner_ref, locale, variables_schema, component_refs[], lifecycle_state, approval_ref, content_hash.
- PromptPackage: package_id, ordered_segments[], resolved_variables_ref, context_manifest_ref, policy_decision_ref, template_versions[], package_hash, created_at.
- PromptEvaluation: evaluation_id, package_version, suite_ref, evaluator_version, metrics, failed_cases[], result_state, created_at.
- PromptDelivery: delivery_id, package_hash, task_id, destination_ref, acknowledgement_state, trace_ref.
All identifiers are stable references; secrets and unrestricted personal data must not be copied into audit records.

## 4. Dependencies and integration
- A1.1 provides orchestration entry and result handoff.
- A1.2/A1.3 provide model metadata and capability declarations; A1.7 does not manage provider credentials.
- A1.4/A1.5 provide selected model and route constraints; A1.7 may validate compatibility but cannot override selection/routing.
- A1.6 supplies task identity, dependencies, execution state and delivery destination.
- CORE SECURITY/GOVERNANCE own identity, authorization, policy authority and audit governance.
- CORE DATA ENGINE owns durable storage and data lifecycle; A1.7 uses references and contracts rather than becoming a general data store.

## 5. Permissions and tenancy
Roles: Prompt Reader, Prompt Author, Prompt Reviewer, Prompt Publisher, Prompt Evaluator, Prompt Auditor and Tenant Administrator. Apply least privilege, tenant/workspace isolation, immutable approval records and separation of author/reviewer/publisher where configured. Administrative role does not bypass platform security.

## 6. Observability
Record request and correlation IDs, template/version references, policy result, package hash, token estimates, evaluation outcome, delivery status and latency. Redact prompt bodies and sensitive variables by default. Metrics include composition failures, unresolved variables, policy denials, evaluation pass rate, regression rate, delivery failures and estimated prompt-token usage.

## 7. Failure and recovery
Fail closed for missing authorization, policy service failure, cross-tenant context and unapproved versions. Retry only transient delivery/evaluation failures with bounded backoff and idempotency keys. Never retry a policy denial as if it were a transient error. Preserve failed-run trace and allow safe replay only after revalidation.

## 8. Pricing and commercial metering
A1.7 is a licensable CORE component. Potential billable dimensions: active prompt/template capacity, evaluation runs, optimization jobs, governed workspace seats and audit retention tier. No customer prices are fixed in this specification. Metering must be transparent, attributable to tenant/workspace and separated from provider model charges.

## 9. Acceptance criteria
1. Every request is normalized into a validated canonical contract.
2. Templates and published versions are immutable and discoverable by authorized scope.
3. Composition is deterministic for the same versioned inputs.
4. Required variables are validated; sensitive values are redacted.
5. Context injection enforces permissions, classification and tenant isolation.
6. Policy decisions are versioned, explainable and fail closed.
7. Changes require configured review and preserve full history.
8. Evaluation reports are reproducible within declared tolerances.
9. Optimization candidates cannot replace production prompts without approval.
10. Delivery includes a verifiable package hash and correlated audit trace.
11. Errors, retry behavior and permission boundaries have automated tests.
12. UI supports drill-down from A1.7 to each of its ten levels and exposes configuration, status, errors, tests and usage.

## 10. Implementation status and next work
This document defines the architecture and acceptance contract only. It does not claim that runtime services, database schemas, APIs, UI screens, provider connections or automated tests have been implemented. Implementation must be split into reviewed changes, tested locally, and must not require GitHub Actions. The next A1 child after A1.7 is A1.8 Context Management Engine, subject to the CORE 1 sequence and confirmation of naming.
