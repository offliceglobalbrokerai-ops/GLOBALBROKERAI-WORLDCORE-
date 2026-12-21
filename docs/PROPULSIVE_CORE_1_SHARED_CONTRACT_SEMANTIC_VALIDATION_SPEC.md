# CORE 1 — CONTRACT SEMANTIC VALIDATION AND COMPATIBILITY SPECIFICATION

Status: BOOTSTRAP — NOT GATE-VERIFIED  
Applies to: schemas/propulsive_core_1/  
Schema dialect: JSON Schema Draft 2020-12  
Scope: A1–A10 cross-module contracts

## 1. Purpose

JSON Schema validates shape and local constraints. It does not by itself prove authorization, referential integrity, lifecycle legality, tenant ownership, hash binding, event ordering, idempotency, budget accounting or semantic consistency between records. This specification defines the additional validation layer required before any contract is trusted in production.

## 2. Validation pipeline

The validator must execute deterministic stages and preserve evidence for each stage:

1. Input byte-size and encoding gate.
2. Strict JSON parser; reject duplicate object keys and non-finite numeric values.
3. Schema dialect and schema-version resolution.
4. Local reference resolution from a pinned, integrity-checked schema bundle.
5. JSON Schema validation with format assertion explicitly enabled.
6. Contract-specific semantic validation.
7. Identity, tenant and workspace binding against authenticated server context.
8. Authorization and policy decision recheck at point of use.
9. Cross-reference existence, owner and version checks.
10. Lifecycle transition and optimistic-concurrency checks.
11. Idempotency and replay checks for mutating operations.
12. Provenance, content-hash and attestation binding checks.
13. Resource/deadline/budget checks.
14. Structured validation report and audit event.

A stage can be NOT_APPLICABLE only when the contract profile explicitly documents why. Missing required validation is NOT_RUN, never PASS.

## 3. Shared semantic invariants

### 3.1 Identity and tenancy
- Tenant and workspace are derived from authenticated server-side identity and membership, not trusted from request JSON.
- Every referenced object is checked for tenant/workspace ownership.
- Cross-tenant references are denied even if an opaque identifier is guessed or leaked.
- Delegated actors must have an unexpired delegation and narrower or equal scopes.
- System/service identities are bound to an approved workload identity.

### 3.2 Time
- All timestamps parse as RFC 3339 date-time with timezone.
- Expiry must be later than issuance/creation where both exist.
- Deadline and expiry are checked against trusted server time.
- Clock skew tolerance is explicit and bounded per integration.
- A timestamp supplied by a client cannot extend a server-side authorization or approval.

### 3.3 Hashes and provenance
- SHA-256 values are lowercase-normalized before comparison.
- A hash is recomputed from canonical bytes, not trusted from the producer.
- Canonicalization rules are versioned and unambiguous.
- Artifact changes invalidate dependent validation attestations.
- Provenance references resolve to immutable source snapshots or explicitly versioned mutable records.

### 3.4 Scope and policy
- Requested scopes must be a subset of actor/delegated scopes.
- ALLOW decisions must include policy ID/version, evaluator version and audit reference.
- DENY cannot be overridden by client input.
- REQUIRE_APPROVAL is not equivalent to ALLOW.
- DEFER cannot trigger side effects.
- Missing/expired policy or unavailable mandatory evaluator fails closed.

### 3.5 Lifecycle
- State transitions are defined as explicit directed graphs.
- Terminal states cannot transition back to active states except through a new execution or explicit recovery operation.
- State updates use monotonic version numbers or compare-and-set.
- Stale state versions produce a conflict, not a last-write-wins overwrite.
- Cancellation records completed side effects and cannot imply rollback where none occurred.

## 4. Contract-specific semantic rules

### 4.1 Global Request Envelope (A2)
- Exactly one input representation is active: text, artifact_ref, structured_payload or event_ref.
- The authenticated principal overrides untrusted actor/tenant/workspace hints.
- operation must map to a registered operation and declared scopes.
- idempotency key is mandatory for configured mutating operations.
- deadline cannot exceed server policy maximum.
- locale and jurisdiction must be recognized registry values or explicitly marked unsupported.

### 4.2 Task / Execution (A1)
- request_id must resolve to an accepted request within the same tenant/workspace.
- parent task and dependency references must not create forbidden cycles.
- state transition must be legal for the current state and state_version.
- completed requires a result reference and completion evidence.
- partially_completed must enumerate completed and incomplete steps.
- cancellation must preserve side-effect and compensation status.
- a run must bind to immutable workflow and plan versions.

### 4.3 Context Reference (A9)
- object_id/version/hash must resolve to an immutable or version-pinned data object.
- owner, tenant and workspace must match the retrieval principal's authorized scope.
- trust_status cannot be upgraded by the consumer.
- purpose_of_use must be compatible with consent, rights, classification and retention rules.
- expired or revoked permissions block retrieval.
- data-residency restrictions apply to the actual storage and processing location.

### 4.4 Workflow Run (A1)
- graph_hash is recomputed from canonical graph representation.
- every edge endpoint references a declared node.
- graph cycle rules follow node/workflow policy; prohibited cycles are rejected.
- node versions are pinned for the lifetime of a run.
- concurrency and retry values remain within A5 policy limits.
- compensation graph references are valid and do not imply guaranteed rollback.
- publish and approval identities must have corresponding authorization evidence.

### 4.5 Model Invocation / Route (A1)
- provider/model/version must exist in the approved model registry.
- selected region must satisfy residency and jurisdiction policy.
- model capabilities must satisfy task requirements.
- context and prompt versions are immutable references.
- privacy_mode must be consistent with provider processing terms and data classification.
- budget and deadline are checked before dispatch.
- actual provider/model identity and usage receipt are recorded after completion.

### 4.6 Tool Action (A3/A4)
- connector version and capability must be registered and enabled.
- requested operation must be included in the capability manifest.
- authorization decision must be current, scoped to this action and actor.
- high-impact action requires configured approval evidence.
- same idempotency key with same digest returns the prior outcome; same key with a different digest is a conflict.
- unknown external outcome must not be blindly retried.
- side-effect class cannot be downgraded by the connector response.
- external receipt is retained where the provider supports one.

### 4.7 Validation Attestation (A1.10)
- subject_hash is recomputed from exact subject bytes under the declared canonicalization rule.
- profile, ruleset and validator manifest versions are immutable and retrievable.
- mandatory checks cannot be skipped, NOT_RUN or INCONCLUSIVE for PASS.
- PASS_WITH_WARNINGS requires no blocking finding and explicit allowed warning policy.
- attestation expiry and revocation are checked at every release use.
- any subject or validator-manifest mismatch invalidates the attestation.
- aggregate scores cannot override a mandatory failed check.

### 4.8 Event Envelope (A10)
- producer_module identity is authenticated and matches the registered service.
- event_type and event_version resolve to a registered schema.
- aggregate_version and sequence_number are monotonic within the declared aggregate ordering scope.
- event_id and idempotency identity are unique within retention scope.
- payload size, classification and residency are enforced.
- payload_ref ownership and access are checked by consumer.
- replay is explicitly marked and authorized; irreversible side effects require replay-specific controls.

### 4.9 Resource / Budget (A5)
- resource class and unit are compatible.
- numeric values are finite and bounded.
- reservation expiry is enforced and reservations cannot be double-spent.
- budget accounting is idempotent and attributable to tenant/workspace/task.
- measured usage cannot be negative or exceed physical accounting bounds without an anomaly.
- a budget rejection cannot be bypassed by retrying under a new task identity without policy.

### 4.10 Policy Decision (A4/A8)
- policy ID/version and evaluator version resolve to approved immutable artifacts.
- decision input hash binds the evaluated facts.
- ALLOW expiry is short-lived and appropriate to operation risk.
- REQUIRE_APPROVAL includes the exact action scope and approval requirement.
- DENY remains terminal for the evaluated request unless a new policy evaluation occurs.
- policy engine outage produces a fail-closed result for protected operations.
- reason codes are stable, machine-readable and non-sensitive.

### 4.11 Error / Recovery (A1/A10)
- error_code maps to a registered taxonomy entry.
- retryability is consistent with side-effect and idempotency semantics.
- diagnostic references are access-controlled and tenant-bound.
- retry_after cannot exceed deadline or policy limits.
- compensation references must resolve to authorized compensating operations.
- terminal error states cannot silently return to running.
- safe_message is suitable for the caller; restricted diagnostics never leak in public responses.

## 5. Error taxonomy

Minimum stable families:
- request.schema_invalid
- request.operation_unknown
- identity.authentication_required
- identity.tenant_mismatch
- authorization.scope_denied
- policy.missing_or_expired
- reference.not_found_or_not_visible
- reference.version_mismatch
- integrity.hash_mismatch
- workflow.graph_invalid
- workflow.transition_invalid
- idempotency.key_payload_conflict
- event.duplicate
- event.ordering_conflict
- resource.quota_exceeded
- resource.budget_exceeded
- dependency.unavailable
- execution.deadline_exceeded
- validation.attestation_invalid
- validation.blocked
- recovery.action_not_safe

Public messages are deliberately generic. Internal diagnostics are separate protected references.

## 6. Versioning and compatibility policy

Contract versions use MAJOR.MINOR.PATCH:
- MAJOR: incompatible field removal/type/meaning changes, changed requiredness, changed security semantics or changed enum meaning.
- MINOR: backward-compatible optional additions and new optional enum values only when consumers are designed to tolerate them.
- PATCH: clarifications and non-semantic corrections that do not alter accepted/rejected instances.

Every producer and consumer declares supported ranges. A deployment is blocked if a producer emits a version no active consumer supports. Deprecation requires owner, impact analysis, migration path, sunset date and telemetry showing consumer adoption. No silent schema coercion is allowed.

## 7. Conformance test matrix

Each contract requires:
- valid minimal instance;
- valid maximal instance;
- missing required field;
- unknown field;
- wrong primitive type;
- invalid enum;
- invalid timestamp/format;
- malformed identifier/hash;
- tenant mismatch;
- unauthorized reference;
- stale version;
- duplicate idempotency key;
- same key with altered payload;
- expired permission/approval;
- policy unavailable;
- oversized payload;
- prohibited side effect;
- unsupported schema version;
- backwards-compatible optional addition;
- breaking change rejection;
- canonical hash mismatch.

The test harness records fixture ID, contract ID/version, validator version, expected result, actual result and failure details. Negative fixtures must assert the specific error family, not merely any rejection.

## 8. Required validator implementation

Recommended module layout (proposed, not yet implemented):
- worldcore/contracts/registry.py
- worldcore/contracts/loader.py
- worldcore/contracts/schema_validator.py
- worldcore/contracts/semantic_validator.py
- worldcore/contracts/identity_binding.py
- worldcore/contracts/reference_resolver.py
- worldcore/contracts/compatibility.py
- worldcore/contracts/report.py
- worldcore/contracts/cli.py
- tests/contracts/

The loader pins the schema bundle by manifest hash, rejects remote reference fetching by default, resolves local references from a closed bundle and prevents path traversal. The validator uses the already declared jsonschema dependency, but runtime versions must be pinned in the lock/dependency inventory. Format checking is explicitly enabled. Semantic checks are injected as narrow interfaces to A4, A8, A9 and A5; the schema validator must not create alternate identity or policy authorities.

## 9. Validation report contract

Every validation run produces a structured report containing:
- report_id, run_id, timestamp;
- repository, branch, exact tree/schema-bundle hash;
- schema dialect and registry version;
- validator and dependency versions;
- contract IDs and versions evaluated;
- fixture totals and per-fixture outcomes;
- schema errors and semantic findings;
- unresolved references and compatibility results;
- security/tenant checks and policy decisions;
- execution command and exit code;
- final status: PASS, WARNING, FAIL or NOT_VERIFIED.

PASS is permitted only when all required checks ran and passed. WARNING requires a documented non-blocking finding and owner acknowledgement. FAIL and NOT_VERIFIED block release and GitHub write through the future CORE 0 gate.

## 10. Acceptance criteria

- [ ] All eleven schemas parse as JSON.
- [ ] All eleven schemas validate against Draft 2020-12 meta-schema.
- [ ] All local references resolve from a pinned offline bundle.
- [ ] Registry manifest matches actual files and declared owners.
- [ ] Positive and negative fixtures exist for every contract.
- [ ] Format assertion is enabled and tested.
- [ ] Duplicate JSON keys and non-finite numbers are rejected.
- [ ] Semantic invariants are implemented and tested.
- [ ] Tenant and authorization checks use authoritative services.
- [ ] Hash and provenance checks use canonical bytes.
- [ ] Idempotency and replay tests cover side effects.
- [ ] Compatibility tests cover supported producer/consumer ranges.
- [ ] Validation report is hash-bound to exact schema bundle.
- [ ] No contract is promoted from proposed without evidence.
- [ ] CORE 0 gate blocks on missing, skipped or inconclusive mandatory checks.

## 11. Current evidence status

The schema and documentation files are bootstrap artifacts. This specification does not claim that Python validators, test fixtures, CORE 0/local gate integration, semantic enforcement, or runtime contracts have been implemented. No tests or schema meta-validation were run during this documentation/schema bootstrap. Do not mark the registry as validated or approved until the full gate has executed on the exact committed tree.
