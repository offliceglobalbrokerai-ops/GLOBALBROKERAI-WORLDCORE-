# GLOBALBROKERAI UNIQ-X — ORIGINALITY & TECHNICAL ADVANTAGE STANDARD
Version: 1.0
Status: Approved design baseline; automated enforcement not implemented
Applies to: CORE 0, CORE 1 and every subsequent core, module, service, feature and user-facing offer
Target branch: `feature/asia-world-core-x`

## 1. Mission
Every project component must be deliberately differentiated, technically rigorous, independently useful and evaluated against the strongest relevant known alternatives. The objective is to build components that can outperform the best available solutions in their defined domain. This is an engineering objective, not a pre-verified claim that any component is already the world's best.

## 2. Required identity record
Every component must have a stable identifier and a component record containing:
- identifier, canonical name, version and lifecycle status;
- parent core/module and exact hierarchy;
- problem statement, intended users and measurable outcomes;
- scope, explicit non-goals and responsibility boundaries;
- inputs, outputs, data contracts and dependencies;
- permissions, trust boundaries, privacy and retention rules;
- failure modes, recovery behavior and observability;
- UI/interaction requirements where applicable;
- implementation status, test evidence and known limitations;
- provenance of original design and all third-party components;
- pricing/monetization classification where applicable, without inventing unapproved prices.

## 3. Originality and differentiation
Before specification approval:
1. Describe the component's own purpose and unique contribution.
2. Identify similar concepts, products, standards and open-source projects.
3. Separate genuinely original design decisions from standard industry patterns and third-party capabilities.
4. Record what is reused, integrated, independently designed or independently implemented.
5. Search for functional overlap with existing GLOBALBROKERAI components and document boundaries.
6. State what evidence would falsify the originality or differentiation claim.

Do not label a routine feature, renamed pattern or third-party capability as original invention. Similarity does not automatically imply copying; record evidence and assess intellectual-property risk appropriately.

## 4. Competitive benchmark
Every component must have a domain-specific benchmark plan before implementation is considered complete:
- identify relevant leading alternatives using current, attributable sources;
- compare equivalent scope and conditions, not marketing claims;
- define reproducible scenarios, datasets, hardware, software versions and configurations;
- define metrics and measurement method before testing;
- record source date, version, geographic/market scope and limitations;
- distinguish independently measured results, vendor-published claims and unverified assumptions;
- repeat tests where results are noisy and disclose uncertainty.

Possible metrics include latency, throughput, accuracy, availability, recovery time, resource use, total cost, security properties, interoperability, usability, accessibility and maintainability. Select only metrics relevant to the component.

## 5. Technical advantage claims
Use these evidence labels:
- TARGET — desired future result, not achieved.
- HYPOTHESIS — reasoned but untested expectation.
- DOCUMENTED — supported by an attributable source, not independently reproduced.
- MEASURED — reproduced under a recorded test protocol.
- INDEPENDENTLY VERIFIED — checked by a party or process independent of the implementation team.

A claim of superiority requires like-for-like measured evidence against named alternatives. State the tested version, configuration, workload, date, sample size, uncertainty and limitations. If no fair comparison exists, mark NOT VERIFIED. Never convert a design intention into a performance claim.

## 6. Completeness and engineering quality
A component specification must define, where relevant:
- all hierarchy levels and user journeys;
- functional behavior and configuration choices;
- API and data schemas, validation and compatibility;
- authentication, authorization and tenant isolation;
- privacy, security, threat model and abuse cases;
- errors, timeouts, retries, idempotency and recovery;
- resource limits, scalability and graceful degradation;
- telemetry, auditability and operational controls;
- tests, acceptance criteria and failure injection;
- accessibility, localization and documentation;
- dependency and license inventory;
- migration, versioning and deprecation strategy.

Do not add arbitrary levels merely to increase the count. Every level must represent a distinct responsibility or meaningful user decision.

## 7. Non-duplication and architecture boundaries
Maintain a component responsibility map. Before adding a component, inspect existing components and contracts. Shared behavior belongs in a clearly owned common service only when that reduces duplication without creating unsafe coupling. Record dependencies, direction of calls, data ownership and forbidden dependencies. No component may silently take ownership of credentials, payments, legal decisions or another domain's authoritative records.

## 8. Intellectual property, provenance and licensing
Maintain evidence for authorship and contribution history. Record third-party code, packages, models, datasets, APIs, standards and generated assets with exact versions, origins, license/terms, notices and restrictions. A permissive license does not remove attribution, notice or patent conditions. Unclear rights block inclusion or release until resolved. This standard does not itself establish patentability, copyright ownership or freedom to operate.

## 9. UNIQ-X quality gate
Before a component is accepted as specified:
- identity and responsibility boundaries are complete;
- originality/differentiation analysis is recorded;
- competitive benchmark plan is recorded;
- technical claims have evidence labels;
- architecture overlap has been reviewed;
- security, privacy, permissions and licensing have been addressed;
- acceptance criteria and test plan are defined.

Before implementation is accepted:
- required tests actually run and pass;
- benchmark results are recorded where measurable;
- limitations and regressions are disclosed;
- implementation matches the approved specification;
- all applicable BUILD QUALITY gates pass.

Any mandatory item marked missing, failed or NOT VERIFIED blocks acceptance at the relevant stage. A specification may be committed as a bootstrap design artifact only when explicitly marked BOOTSTRAP — NOT GATE-VERIFIED; this does not certify implementation or competitive superiority.

## 10. Decision states
- PASS — required evidence exists and all mandatory checks pass.
- WARNING — non-blocking limitation disclosed; owner acknowledgement recorded.
- FAIL — a required condition failed.
- NOT VERIFIED — evidence or execution is missing.
- DEFERRED — comparison or validation cannot yet be performed; next action and owner are recorded.

No aggregate score may conceal a failed critical criterion. Report dimensions separately.

## 11. Governance and change control
Changes to this standard require a versioned proposal, rationale, compatibility review and explicit owner approval. Each component record links to its specification, implementation, tests, benchmark evidence and Git history. Every repository write updates the development ladder and records exact changed paths, commit, test status, security/license status and post-write verification.

## 12. Current status
This document defines a governance standard only. UNIQ-X is not yet automated or enforced by a working CORE 0 gate. No component is declared world's best by this document. The first rollout is a documentation bootstrap and is NOT GATE-VERIFIED.
