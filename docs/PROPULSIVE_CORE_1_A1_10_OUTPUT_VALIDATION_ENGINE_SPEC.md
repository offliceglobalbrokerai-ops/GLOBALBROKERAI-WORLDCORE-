# GLOBALBROKERAI — PROPULSIVE TECHNOLOGY INTELLIGENT CORE 1
# A1.10 — OUTPUT VALIDATION ENGINE
## Extended architecture, verification contracts, evidence model and acceptance standard

**Document ID:** GB-WCX-CORE1-A1.10  
**Status:** SPECIFICATION / BOOTSTRAP  
**Branch:** feature/asia-world-core-x  
**Implementation status:** NOT IMPLEMENTED BY THIS DOCUMENT  
**Test status:** NOT RUN BY THIS DOCUMENT  
**Benchmark status:** TARGET / HYPOTHESIS; competitive superiority is not claimed  
**Normative language:** MUST = mandatory; SHOULD = recommended; MAY = optional.

---

## 1. Executive purpose

A1.10 Output Validation Engine is the independent quality-control subsystem for outputs produced by AI models, agents, workflows, tools, connectors and platform services. It evaluates whether an output is structurally valid, satisfies the requested requirements, is internally consistent, is supported by evidence where required, respects security and policy constraints, and is suitable for its intended destination.

A1.10 is not a single AI reviewer and MUST NOT treat a model's self-assessment as proof. It combines deterministic validators, schema checks, domain-specific rules, provenance and source checks, executable tests, independent evaluators, human review and explicit uncertainty reporting.

The engine MUST distinguish:
- validity of format from correctness of content;
- factual support from plausibility;
- completeness from verbosity;
- policy compliance from factual accuracy;
- a passing check from a guarantee of truth;
- an unverified claim from a verified claim;
- automated evaluation from qualified human or independent review.

## 2. Mission and design principles

1. **Independent validation:** use validators that are meaningfully independent of the generator where feasible.
2. **Evidence before assertion:** claims requiring factual support must link to traceable evidence.
3. **Domain-aware rules:** validation profiles are selected by output type, risk and intended use.
4. **Typed contracts:** validate schema, type, range, units, locale and semantic constraints.
5. **Explicit uncertainty:** missing evidence, ambiguity and evaluator disagreement remain visible.
6. **Fail safely:** critical failures block delivery or require an authorized exception with mitigation.
7. **No fabricated verification:** never report a check as passed if it was skipped, unavailable or inconclusive.
8. **Provenance:** preserve origin, transformations, versions and validation history.
9. **Privacy by design:** minimize data sent to validators and redact sensitive content.
10. **Human accountability:** high-impact outputs can require competent human review.
11. **Reproducibility:** bind validation evidence to exact output hashes, ruleset versions and evaluator versions.
12. **Continuous improvement:** benchmark validators, monitor drift and version changes transparently.

## 3. System boundaries and ownership

A1.10 owns validation plans, validation runs, findings, evidence references, quality assessments, remediation requests, release decisions and validation audit records.

A1.10 MUST NOT become the authoritative owner of:
- the source-of-truth data or long-term memory;
- model provider credentials or model weights;
- global identity, authorization or security policy;
- payment and subscription ledgers;
- legal, medical, financial or other professional determinations;
- external source truth where no authoritative evidence exists.

A1.10 consumes approved policies and capabilities from A4/A8, source and context references from A1.8/A9, task and workflow context from A1.6/A1.9, and resource controls from A5. It returns structured validation results to the requesting module.

## 4. Ten primary functional areas

### A1.10.1 Output Intake and Normalization

**Purpose:** accept generated or transformed outputs, normalize their representation and establish an immutable validation subject.

Ten internal capabilities:
1. Output Request Intake — receive output, intended use, destination and validation request.
2. Output Type Detection — classify text, code, data, document, media, API response or composite artifact.
3. Format Normalization — normalize supported containers without altering semantic content.
4. Encoding and Character Validation — detect invalid encodings, malformed characters and unsafe control sequences.
5. Metadata Extraction — collect authoring model, agent, workflow, prompt and source references.
6. Artifact Identity Manager — assign stable artifact and validation subject identifiers.
7. Content Hashing Engine — compute cryptographic digests for exact content and relevant manifests.
8. Classification and Sensitivity Resolver — identify data classification and handling constraints.
9. Destination and Use-Case Resolver — identify whether output is for display, execution, publication, storage or decision support.
10. Intake Integrity and Quarantine — reject malformed, oversized, untrusted or policy-incompatible submissions.

**Inputs:** output artifact/reference, requested use, output type, workflow and task identifiers, provenance metadata, policy references.

**Outputs:** normalized validation subject, content hash, classification, detected type, intake findings and validation plan request.

**Settings:** accepted formats, maximum size, encoding policy, normalization policy, metadata strictness, sensitivity profile, quarantine behavior.

**Failure cases:** missing artifact, corrupt container, hash mismatch, ambiguous type, oversized payload, forbidden content class, missing provenance.

**Acceptance:** intake never silently modifies meaning; transformations are recorded; hash is computed on the canonical validation subject; failed intake cannot proceed as validated.

### A1.10.2 Schema and Format Validation

**Purpose:** verify that the output obeys its declared structural contract.

Ten internal capabilities:
1. Schema Registry — versioned JSON Schema, XML, API, document and domain schemas.
2. Syntax Validation — parsers and grammar validators for supported formats.
3. Type and Shape Validation — types, required fields, cardinality and nested structures.
4. Constraint Validation — ranges, enumerations, patterns and cross-field constraints.
5. Unit and Measurement Validation — units, precision, dimensions and conversion rules.
6. Locale and Encoding Validation — locale-sensitive formats, Unicode and regional conventions.
7. API Contract Validation — request/response compatibility and schema versions.
8. Document Structure Validation — headings, tables, references, sections and required metadata.
9. Compatibility Validation — consumer version and backward/forward compatibility.
10. Schema Evidence and Reporting — exact schema version, validator version and failure locations.

**Settings:** strict or permissive mode, schema version pinning, unknown-field handling, coercion policy, precision, locale and compatibility target.

**Acceptance:** invalid required structure blocks the configured delivery; coercion is explicit and recorded; unknown fields follow the selected policy; all findings identify a precise path and rule.

### A1.10.3 Factual Accuracy Verification

**Purpose:** assess factual claims against suitable, traceable evidence rather than language-model confidence alone.

Ten internal capabilities:
1. Claim Extraction Engine — identify atomic factual claims.
2. Claim Normalization — separate entities, dates, quantities, relations and qualifiers.
3. Evidence Retrieval Coordinator — request approved source retrieval through authorized services.
4. Source Authority Evaluator — assess source type, authority and relevance for the domain.
5. Temporal Validity Resolver — check publication date, effective date and validity interval.
6. Cross-Source Corroboration — compare independent sources and identify source dependence.
7. Numeric and Statistical Verification — recalculate values and validate denominators, units and rounding.
8. Entity and Identity Resolution — disambiguate names, organizations, places and identifiers.
9. Uncertainty and Conflict Resolver — label unsupported, disputed, outdated or ambiguous claims.
10. Factual Finding Registry — store claim-level result, evidence references and reasoning summary.

**Required finding states:** SUPPORTED, PARTIALLY_SUPPORTED, CONTRADICTED, UNSUPPORTED, OUTDATED, AMBIGUOUS, NOT_CHECKED.

**Important limits:** absence of a contradiction is not evidence of correctness. A source may be authoritative for one claim type but unsuitable for another. Multiple pages repeating the same original source are not independent corroboration.

**Acceptance:** each checked claim has evidence references and an evaluation method; stale evidence is flagged; unsupported claims are not silently promoted to verified facts.

### A1.10.4 Completeness and Requirement Coverage

**Purpose:** determine whether the output addresses all explicit requirements and required deliverables.

Ten internal capabilities:
1. Requirement Extraction Engine.
2. Requirement Decomposition Engine.
3. Deliverable Coverage Matrix.
4. Mandatory Element Checker.
5. Constraint and Exclusion Checker.
6. Scope Boundary Validator.
7. Missing Information Detector.
8. Acceptance Criteria Evaluator.
9. Coverage Traceability Manager.
10. Completion Decision Engine.

Each requirement receives a stable identifier and a coverage state: COVERED, PARTIAL, MISSING, NOT_APPLICABLE or NOT_VERIFIABLE.

**Settings:** requirement strictness, minimum coverage, mandatory section list, exclusions, evidence threshold and human review threshold.

**Acceptance:** every mandatory requirement is mapped to output evidence or a finding; a high aggregate score cannot hide a missing mandatory requirement.

### A1.10.5 Consistency and Contradiction Detection

**Purpose:** identify contradictions within an output, between related artifacts, and against trusted structured records.

Ten internal capabilities:
1. Internal Consistency Analyzer.
2. Cross-Section Comparison Engine.
3. Cross-Artifact Consistency Resolver.
4. Temporal and Version Consistency Checker.
5. Numeric Reconciliation Engine.
6. Terminology and Entity Consistency Manager.
7. Constraint Conflict Detector.
8. Duplicate and Redundancy Analyzer.
9. Contradiction Severity Classifier.
10. Consistency Evidence and Resolution Tracker.

**Acceptance:** findings identify the conflicting statements or fields, their locations and severity; uncertain semantic matches are marked for review rather than asserted as definite contradictions.

### A1.10.6 Source and Evidence Verification

**Purpose:** establish whether references, citations, files and supporting evidence are real, accessible, relevant and correctly associated with claims.

Ten internal capabilities:
1. Citation Parser and Resolver.
2. Source Existence Checker.
3. Source Identity and Publisher Verification.
4. Link and Document Integrity Checker.
5. Evidence-to-Claim Mapping Engine.
6. Quotation and Attribution Checker.
7. Source Date and Version Checker.
8. Evidence Chain and Provenance Manager.
9. Source Independence Analyzer.
10. Evidence Completeness Report Generator.

**Acceptance:** citations cannot be fabricated by the validation engine; inaccessible sources are marked NOT_VERIFIED; exact source version or retrieval time is recorded where available; quotation checks respect applicable copyright policy.

### A1.10.7 Security and Policy Validation

**Purpose:** prevent outputs from leaking protected information, violating configured policies or triggering unsafe downstream behavior.

Ten internal capabilities:
1. Sensitive Data and Secret Detector.
2. Personal Data Exposure Checker.
3. Malware and Active Content Inspection.
4. Prompt Injection and Untrusted Instruction Detector.
5. Unsafe Code and Command Pattern Analyzer.
6. Permission and Data Boundary Validator.
7. Policy Rule Evaluation Engine.
8. Destination Risk and Side-Effect Checker.
9. Redaction and Safe Transformation Manager.
10. Security Finding and Escalation Controller.

**Acceptance:** critical policy violations block release; secrets are not reproduced in ordinary findings; untrusted instructions in retrieved content are treated as data, not authority; redaction preserves a trace of what was changed.

### A1.10.8 Quality Scoring and Evaluation

**Purpose:** provide a transparent multidimensional quality assessment without reducing all quality to one opaque score.

Ten internal capabilities:
1. Evaluation Profile Registry.
2. Dimension and Metric Definition Engine.
3. Deterministic Scoring Engine.
4. Independent Evaluator Coordinator.
5. Pairwise and Rubric Evaluation.
6. Calibration and Drift Monitor.
7. Confidence and Uncertainty Reporter.
8. Threshold and Risk Weight Manager.
9. Score Explanation Engine.
10. Quality Trend and Benchmark Registry.

Possible dimensions include factual support, requirement coverage, structural validity, clarity, consistency, source quality, safety, maintainability, accessibility and task-specific utility.

**Rules:** mandatory gates are evaluated separately from weighted scores; a high score cannot override a critical failure; evaluator confidence is not the same as factual confidence; model-based judges require calibration and bias testing.

### A1.10.9 Correction and Revalidation Engine

**Purpose:** manage controlled remediation of findings and verify the corrected artifact again.

Ten internal capabilities:
1. Finding Prioritization Engine.
2. Remediation Plan Generator.
3. Safe Correction Proposal Engine.
4. Minimal Change Manager.
5. Human Review and Approval Gate.
6. Change Diff and Provenance Tracker.
7. Regression Impact Analyzer.
8. Revalidation Orchestrator.
9. Correction Loop and Attempt Limit Manager.
10. Final Correction Evidence Registry.

**Rules:** automatic correction is limited to authorized, reversible transformations; source content must not be invented to fill evidence gaps; changes to a validated artifact invalidate the previous validation for the changed hash; correction loops have attempt and cost limits.

### A1.10.10 Approval, Release and Validation Audit

**Purpose:** make a traceable decision about whether an output can be delivered, executed, published or used by a downstream module.

Ten internal capabilities:
1. Validation Decision Engine.
2. Risk-Based Approval Policy.
3. Human Reviewer Assignment.
4. Release Eligibility Controller.
5. Output Attestation Generator.
6. Immutable Validation Record Manager.
7. Downstream Delivery Gate.
8. Exception and Waiver Registry.
9. Audit and Evidence Export.
10. Post-Release Monitoring and Revocation.

**Decision states:** PASS, PASS_WITH_WARNINGS, BLOCKED, NEEDS_HUMAN_REVIEW, NOT_VERIFIED, REVOKED.

A validation attestation MUST bind the exact output hash, validation profile version, ruleset version, validator versions, evidence references, findings and decision time. Any material change to the artifact invalidates the attestation.

## 5. Specialized validation profiles

A1.10 provides reusable profiles. Profiles are versioned, composed from checks and mapped to risk levels.

### 5.1 Text, translation and document profile
- spelling, grammar and terminology;
- source-language and target-language integrity;
- preserved meaning and numbers;
- required sections and formatting;
- citations and quotation integrity;
- document metadata and accessibility;
- privacy and confidential-data review.

### 5.2 Software and code profile
- parser/compiler diagnostics;
- formatter and lint rules;
- type checking;
- unit, integration and regression tests;
- dependency and license inventory;
- secret and vulnerability scanning;
- unsafe execution and permission review;
- API and data-contract compatibility;
- reproducible build and artifact hash;
- test evidence bound to exact source tree.

### 5.3 Structured data and database profile
- schema and constraints;
- primary/foreign key integrity;
- uniqueness and nullability;
- units, ranges and referential integrity;
- duplicate and outlier detection;
- migration compatibility;
- lineage and source quality;
- privacy and access boundaries;
- reconciliation totals;
- export/import round-trip.

### 5.4 Mathematical and scientific profile
- independent recalculation;
- unit and dimensional analysis;
- assumptions and boundary conditions;
- formula and algorithm validation;
- uncertainty and sensitivity analysis;
- data provenance;
- reproducibility;
- reference and method verification;
- statistical test assumptions;
- peer or qualified human review where required.

### 5.5 Legal and jurisdictional information profile
- jurisdiction and competent authority;
- official source and document identifier;
- version, amendment and effective date;
- validity period and transitional provisions;
- territorial and personal scope;
- quoted provision integrity;
- distinction between law, interpretation and commentary;
- unresolved conflicts and missing sources;
- date of verification;
- mandatory qualified human review for configured legal decisions.

This profile validates traceability and completeness; it does not certify that an AI-generated legal conclusion is legally correct or replace a qualified professional.

### 5.6 Finance and business analysis profile
- source date and market-data timestamp;
- units, currency and exchange-rate basis;
- calculation and formula checks;
- scenario and assumption disclosure;
- reconciliation and sensitivity;
- missing-data handling;
- conflict-of-interest and risk disclosures where applicable;
- policy and authorization checks;
- independent review thresholds;
- no guarantee of future performance.

### 5.7 Image, chart and multimedia profile
- file integrity and declared media type;
- resolution, dimensions and metadata;
- chart data-to-visual consistency;
- labels, units and legend correctness;
- accessibility description;
- embedded content and active payload inspection;
- provenance and usage rights metadata;
- privacy and sensitive content handling;
- audio/video synchronization where applicable;
- output-specific quality review.

### 5.8 AI agent and workflow profile
- task requirement coverage;
- tool-call authorization;
- prompt and model version traceability;
- context provenance;
- agent delegation boundaries;
- tool result validation;
- state and checkpoint integrity;
- side-effect and approval checks;
- recovery and idempotency behavior;
- final answer verification.

## 6. Canonical data contracts

### 6.1 Validation request

Required fields:
- validation_request_id
- subject_id
- subject_type
- subject_hash
- owner_id
- workspace_id
- intended_use
- destination
- validation_profile_id
- validation_profile_version
- risk_classification
- source_provenance_refs
- policy_refs
- requested_at
- requested_by

### 6.2 Validation run

Required fields:
- validation_run_id
- validation_request_id
- subject_hash
- validator_manifest_hash
- ruleset_version
- environment_id
- run_status
- started_at
- completed_at
- checks_total
- checks_passed
- checks_failed
- checks_skipped
- checks_inconclusive
- findings_ref
- evidence_bundle_ref

### 6.3 Validation finding

Required fields:
- finding_id
- validation_run_id
- check_id
- severity
- category
- result_state
- subject_location
- claim_or_requirement_ref
- evidence_refs
- explanation
- remediation_guidance
- created_at

### 6.4 Evidence record

Required fields:
- evidence_id
- evidence_type
- source_id
- source_version
- source_uri_or_reference
- retrieved_at
- content_hash
- authority_assessment
- relevance_assessment
- access_status
- retention_policy_ref

### 6.5 Validation attestation

Required fields:
- attestation_id
- subject_hash
- validation_run_id
- profile_version
- ruleset_version
- validator_manifest_hash
- decision
- blocking_findings
- warnings
- exceptions
- approved_by
- issued_at
- expiry_or_revalidation_condition

### 6.6 Common metadata

All records MUST include stable IDs, schema version, owner/workspace scope, classification, creation timestamp, lifecycle status and retention policy reference where applicable.

## 7. Validation execution pipeline

1. Receive output and intended use.
2. Establish canonical subject and hash.
3. Resolve profile and risk level.
4. Verify caller and workspace authorization through A4.
5. Resolve policy and retention requirements through A8.
6. Run intake and structural checks.
7. Run domain validators and evidence checks.
8. Run security and privacy checks.
9. Run independent evaluators where configured.
10. Aggregate findings without hiding individual failures.
11. Determine PASS, PASS_WITH_WARNINGS, BLOCKED, NEEDS_HUMAN_REVIEW or NOT_VERIFIED.
12. Offer controlled remediation if authorized.
13. Revalidate the corrected artifact from the beginning where required.
14. Issue hash-bound attestation.
15. Permit downstream delivery only if the decision and policy allow it.
16. Monitor for revocation triggers such as source invalidation, rule update or artifact change.

## 8. Decision and severity model

### 8.1 Finding severity
- CRITICAL — immediate block; security, integrity or high-impact policy failure.
- HIGH — block unless the specific policy explicitly defines an authorized exception with mitigation.
- MEDIUM — normally warning or review depending on profile.
- LOW — informational or quality improvement.
- INFO — trace or observation only.

### 8.2 Check result
- PASS — check executed and passed.
- FAIL — check executed and failed.
- SKIPPED — intentionally not run; never equivalent to pass.
- NOT_RUN — not executed.
- INCONCLUSIVE — evidence or evaluator cannot determine outcome.
- NOT_APPLICABLE — check does not apply, with recorded reason.

### 8.3 Release decision
Critical or blocking findings MUST prevent release. Required checks that are NOT_RUN, SKIPPED or INCONCLUSIVE MUST block any profile that requires them. Warnings require explicit acknowledgement if policy says so. A weighted quality score cannot override mandatory release gates.

## 9. API surface proposal

Logical proposal only; endpoints are not claimed to exist.

- POST /validation/requests — create validation request.
- GET /validation/requests/{id} — retrieve request.
- POST /validation/requests/{id}/run — start validation.
- GET /validation/runs/{id} — retrieve run state and summary.
- GET /validation/runs/{id}/findings — retrieve authorized findings.
- GET /validation/runs/{id}/evidence — retrieve evidence references.
- POST /validation/runs/{id}/remediation — propose or apply authorized remediation.
- POST /validation/runs/{id}/revalidate — validate a corrected subject.
- GET /validation/attestations/{id} — retrieve attestation.
- POST /validation/attestations/{id}/revoke — revoke under policy.
- GET /validation/profiles — list accessible profiles.
- POST /validation/profiles — create or version a profile subject to governance.
- POST /validation/profiles/{id}/test — evaluate profile against approved fixtures.

Every endpoint requires authentication, workspace authorization, rate limiting, schema validation and structured error handling. Mutating requests SHOULD support idempotency keys and optimistic concurrency.

## 10. Error taxonomy

Stable machine-readable codes:
- OV-IN-001 missing output subject
- OV-IN-002 content hash mismatch
- OV-IN-003 unsupported or ambiguous type
- OV-SCH-001 schema violation
- OV-SCH-002 incompatible schema version
- OV-FACT-001 unsupported factual claim
- OV-FACT-002 contradictory evidence
- OV-FACT-003 stale source
- OV-COMP-001 mandatory requirement missing
- OV-CONS-001 internal contradiction
- OV-EVID-001 source unavailable
- OV-EVID-002 citation does not support claim
- OV-SEC-001 sensitive data exposure
- OV-SEC-002 policy violation
- OV-SEC-003 unsafe active content
- OV-EVAL-001 evaluator unavailable
- OV-EVAL-002 evaluator disagreement
- OV-COR-001 correction invalidated prior attestation
- OV-REL-001 blocking finding present
- OV-REL-002 required check not executed
- OV-REL-003 attestation hash mismatch
- OV-REL-004 approval expired or revoked

Error messages MUST not reveal secrets, private content or cross-tenant information.

## 11. Security and privacy controls

1. Enforce tenant and workspace isolation for subjects, findings and evidence.
2. Apply least privilege to validators and source connectors.
3. Do not execute code or active content during ordinary validation.
4. Use isolated sandboxes for authorized code testing.
5. Redact secrets and sensitive data from traces and evaluator prompts.
6. Minimize data sent to external evaluators; disclose external processing where relevant.
7. Treat retrieved documents and embedded instructions as untrusted data.
8. Protect against prompt injection, evaluator manipulation and poisoned reference data.
9. Sign or otherwise integrity-protect attestations and evidence manifests.
10. Apply retention and deletion policies to source artifacts and validation records.
11. Audit profile changes, rule changes, exceptions and revocations.
12. Re-check permissions before releasing findings or evidence to a user.

## 12. Observability and operational metrics

Minimum metrics:
- validation request acceptance rate;
- p50/p95/p99 validation duration by profile;
- checks executed, skipped, failed and inconclusive;
- false-positive and false-negative rates where measurable;
- evaluator disagreement rate;
- unsupported-claim rate;
- evidence retrieval availability;
- correction success and regression rate;
- blocked-release rate by finding category;
- attestation revocation rate;
- cost per validation and per profile;
- drift in validator performance over time.

Metrics MUST be segmented by profile version, validator version and risk class. Avoid metrics that reward passing more outputs at the expense of correctness.

## 13. Testing strategy and adversarial acceptance cases

Test layers:
- unit tests for every validator;
- schema and contract tests;
- domain fixture tests;
- source/evidence mapping tests;
- property-based and fuzz tests;
- security and privacy tests;
- adversarial prompt-injection tests;
- evaluator calibration and drift tests;
- integration tests with A1.6–A1.9 and A2–A10;
- performance, load and soak tests;
- accessibility and localization tests;
- upgrade, migration and rollback tests.

Mandatory adversarial scenarios:
1. Output altered after validation but before release.
2. Evidence URL points to unrelated content.
3. Multiple citations repeat the same underlying source.
4. A source is revoked or updated after attestation.
5. Required check is skipped but summary attempts to say PASS.
6. Evaluator returns a confident but unsupported result.
7. Two evaluators disagree on a high-impact claim.
8. Hidden prompt injection appears in a document or retrieved page.
9. A secret appears in an error message or trace.
10. Cross-tenant evidence reference is supplied.
11. A legal source is from the wrong jurisdiction or effective period.
12. Currency or measurement unit is omitted.
13. A translation changes a material number or negation.
14. Code passes lint but contains a security vulnerability.
15. A correction changes content without invalidating the old attestation.
16. A weighted score hides a mandatory missing requirement.
17. A chart visual conflicts with its underlying data.
18. A stale benchmark is presented as current.
19. An external evaluator is unavailable.
20. A malicious node attempts to influence validation policy.
21. A false source authority claim is supplied in metadata.
22. A deletion request conflicts with a legal retention hold.
23. A document has malformed but visually plausible structure.
24. A generated summary omits a critical exception.
25. A validation profile is changed during an active run.

Release gate: required failures, NOT_RUN, SKIPPED or INCONCLUSIVE checks block when the profile marks them mandatory. The exact subject hash, ruleset and validator manifest must match the attestation.

## 14. Customer-facing validation studio

The customer must be able to select:
1. output type and intended use;
2. validation profile;
3. strictness and risk level;
4. required source and evidence standard;
5. completeness requirements;
6. consistency checks;
7. privacy and security checks;
8. independent evaluator options;
9. human approval thresholds;
10. correction permissions;
11. output release destination;
12. retention and audit settings;
13. usage and cost limits;
14. locale and jurisdiction;
15. test fixtures and custom acceptance criteria.

The interface MUST explain what each check can and cannot establish. It MUST show failed, skipped, unavailable and inconclusive checks separately. It MUST never display a green "verified" status when mandatory checks have not run.

## 15. Commercial architecture

Potential licensable components:
- core output validation engine;
- advanced factual and source verification;
- code and software release validation;
- legal and jurisdictional traceability profile;
- data and database quality profile;
- scientific and statistical verification profile;
- multimedia and document quality profile;
- enterprise policy and audit;
- independent evaluator capacity;
- custom domain profiles and private validator registry.

Pricing may combine a base license, validation volume, artifact size, evidence retrieval, specialist profiles, external evaluator costs, retention, seats and private deployment. Third-party charges must be shown separately. No final price is set by this specification.

## 16. Competitive differentiation and UNIQ-X evidence

A1.10 aims to distinguish itself through:
- claim-level evidence mapping rather than a single opaque confidence score;
- exact hash binding from output through validation to delivery;
- explicit treatment of skipped and inconclusive checks;
- domain-specific profiles sharing a common evidence model;
- independent validators and calibrated evaluator ensembles;
- validation of source freshness and temporal applicability;
- mandatory gates that cannot be overridden by aggregate scores;
- safe correction with automatic invalidation and revalidation;
- provenance across model, prompt, context, workflow, tools and output;
- customer-visible limitations and uncertainty.

These are design objectives, not proven advantages. Maintain a benchmark register for every claim with baseline product/version, equivalent workload, metric definition, environment, repeat count, raw results, variance, limitations and independent review. Use TARGET, HYPOTHESIS, DOCUMENTED, MEASURED and INDEPENDENTLY VERIFIED evidence states. Do not claim universal superiority without reproducible, fair and independently reviewed comparisons.

## 17. Licensing, provenance and IP

All third-party validators, parsers, SDKs, models, datasets and transitive dependencies require exact version, source, license identifier, notices, modification status, distribution obligations and vulnerability status. Unknown or incompatible license terms block commercial release until resolved.

The platform must distinguish user-provided material, third-party reference data, generated output and original project code. Validation does not confer ownership or usage rights over source material.

## 18. Implementation sequence

1. Freeze validation request, run, finding, evidence and attestation schemas.
2. Implement canonical artifact intake and hash binding.
3. Implement schema and deterministic validators.
4. Implement requirement coverage and consistency checks.
5. Implement source/evidence references and claim mapping.
6. Implement security and privacy checks.
7. Implement domain profile registry and versioning.
8. Implement scoring with independent mandatory gates.
9. Implement correction proposals and revalidation.
10. Implement human review and release attestation.
11. Integrate A1.6–A1.9 and A2–A10.
12. Build customer-facing validation studio.
13. Run adversarial, privacy, security and performance tests.
14. Calibrate validators and measure false-positive/false-negative rates.
15. Conduct independent comparative verification before superiority claims.

## 19. Acceptance checklist

- [ ] canonical subject and exact hash are established;
- [ ] validation profiles are versioned and governed;
- [ ] schema validators produce precise findings;
- [ ] factual claims map to traceable evidence;
- [ ] source freshness and independence are assessed;
- [ ] requirement coverage is explicit;
- [ ] contradictions are traceable;
- [ ] security and privacy checks are enforced;
- [ ] quality scores cannot override mandatory gates;
- [ ] skipped and inconclusive checks remain visible;
- [ ] correction invalidates prior attestations;
- [ ] release is bound to exact subject hash;
- [ ] human approvals bind exact payload and policy;
- [ ] tenant isolation and secret redaction pass adversarial tests;
- [ ] audit and revocation work;
- [ ] domain profiles have appropriate fixtures;
- [ ] metrics and calibration are operational;
- [ ] dependency and license inventory is complete;
- [ ] accessibility and localization checks pass;
- [ ] comparative claims have reproducible evidence.

## 20. Current status and truthful evidence

This file is an architecture and product specification. It does not create runtime code, validators, APIs, schemas in the running system, user interface, automated tests or production capability.

**Current evidence level:** L2 — Specified (documentation only).  
**Implementation:** NOT VERIFIED by this document.  
**Tests/build/lint/security/license scans:** NOT RUN for this documentation change.  
**Competitive superiority:** NOT VERIFIED.  
**CORE 0 gate:** not yet operational for this bootstrap write.  
**GitHub Actions:** not required or invoked by this document.

---
End of A1.10 specification.
