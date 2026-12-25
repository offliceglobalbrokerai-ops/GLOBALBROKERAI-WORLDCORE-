# OMEGA – External Technical Review and Hardening Plan

Review date: 2026-12-25
Reviewed branch: `feature/omega-central-brain`
Scope: repository source inspection and current public security/architecture guidance.
This is a source review, not a penetration test, independent audit, certification, or proof of production readiness.

## Executive finding

OMEGA has a substantial modular control-plane foundation: ten registered function domains, 100 subfunctions per domain, explicit runtime objects, an adapter allowlist, local persistence, evidence/audit facilities, and a permanent local Free Core entitlement boundary.

The current implementation must not yet be described as a fully autonomous, globally production-ready operating system. A registered subfunction, a runtime dispatch route, a bound service method, a successfully executed operation, and a production-ready capability are five different states and must remain distinct in APIs, dashboards, tests, and licensing.

## Evidence-based findings

### P0 – Enforce a deterministic action policy before every service call

The adapter registry maps 61 subfunctions to explicit service keys and method names. This is a useful allowlist, but the adapter currently invokes a bound method with keyword arguments after resolving the method. The adapter layer itself does not demonstrate a central policy decision covering actor identity, tenant, capability, target, risk class, approval evidence, and expiry.

Required target:
- Put all action-capable adapter calls behind one deterministic policy-enforcement point.
- Bind every request to an authenticated actor, tenant/workspace, agent identity, correlation ID, and scoped capability.
- Classify actions by impact and reversibility.
- Require explicit, independently verified human approval for destructive, financial, legal, regulated, external-communication, privilege-changing, and irreversible actions.
- Use short-lived, purpose-bound grants; agents must not grant or expand their own privileges.
- Default to deny, read-only, or recommendation-only when identity, policy, approval, or service health is unavailable.

### P0 – Separate capability states

Expose distinct states, not one ambiguous “implemented” or “ready” flag:
1. `registered`
2. `runtime_route_declared`
3. `service_bound`
4. `contract_validated`
5. `integration_tested`
6. `security_reviewed`
7. `production_approved`

A route backed by an unbound adapter must report unavailable, not operational. A successful dispatch must not be used as evidence that the underlying business outcome is correct.

### P0 – Preserve the difference between read-only inspection and audit writes

Some OMEGA runtimes record kernel events or evidence activity while inspecting state. Such operations may have `mutation_applied=False` for business state and still write audit records. Tests and UI must report both business-state mutation and audit-store writes independently. Use isolated temporary databases for tests and explicitly assert expected event/evidence deltas.

### P1 – Harden adapter input boundaries

The adapter boundary now rejects non-integer sequences, unknown adapter sequences, non-object payloads, payloads over 64 fields, and malformed/oversized keys before invoking a service method. Regression tests were added for these boundaries.

This is input hardening only. It is not a replacement for authentication, authorization, schema validation per adapter, output validation, tenant isolation, or approval enforcement.

### P1 – Add per-adapter request and response schemas

Each adapter should declare:
- required and optional fields;
- exact types, length/range limits, and enumerations;
- tenant and ownership constraints;
- whether the operation is read, write, external, destructive, or privileged;
- idempotency requirements;
- timeout and retry policy;
- result schema and error taxonomy.

Reject unknown fields by default. Validate service output before returning it to another agent or runtime.

### P1 – Agent identity, delegation, and isolation

Give each agent a distinct identity and least-privilege scope. Separate orchestrator, reader, analyst, and actuator roles. Record delegation chains and expiry. Isolate memory, tools, data, and execution contexts by tenant and session. Treat retrieved documents, user content, connector responses, and agent-to-agent messages as untrusted input.

### P1 – Traceability and observability

Add end-to-end correlation and step-level traces across planning, decisions, tool calls, adapters, approvals, and results. Capture timestamps, component versions, actor/agent identity, policy outcomes, retries, errors, latency, resource use, and cost attribution. Redact secrets and sensitive content. Protect audit records against alteration and unauthorized deletion.

### P1 – Safe degradation and recovery

Implement global and per-capability kill switches, rate limits, quotas, deadlines, bounded retries, circuit breakers, safe read-only fallback, backup verification, tested restore procedures, and rollback for code/configuration/prompt/model/tool changes. Add incident runbooks for prompt injection, credential compromise, connector compromise, data leakage, and abnormal agent behaviour.

### P1 – Evaluate agent behaviour, not just code paths

Add deterministic regression datasets and adversarial tests for:
- direct and indirect prompt injection;
- malicious tool output and poisoned memory;
- cross-tenant leakage;
- privilege escalation and unauthorized delegation;
- data exfiltration and SSRF;
- tool misuse and unsafe side effects;
- goal drift and approval bypass;
- malformed payloads, timeouts, retries, and partial failure.

Record evaluation version, test corpus version, result, and release decision. A passing unit suite is necessary but does not replace realistic red-team exercises.

### P2 – Calibrate predictive features

The predictive runtime currently describes a simple endpoint-slope estimate and explicitly marks confidence as uncalibrated. Keep this capability labelled as a heuristic. Before presenting forecasts as reliable, add historical backtesting, baseline comparisons, error metrics by horizon and domain, drift detection, uncertainty intervals, and minimum-data requirements.

### P2 – Software and model supply-chain integrity

Pin dependencies and model/provider versions. Generate and review SBOMs; record provenance and hashes for releases, prompts, policies, adapters, and model configurations. Scan dependencies and secrets. Restrict who can publish tools, prompts, policies, and connector definitions. Preserve rollback paths.

### P2 – Licensing truthfulness

The current entitlement implementation provides permanent local Free Core and operator-configured Premium grants. Premium catalogue entries explicitly remain planned. Do not market a grant as a delivered service. Before commercial licensing, add signed licence documents, issuer/key rotation, expiry and renewal semantics, revocation, offline grace rules, entitlement audit, payment integration boundaries, and tests for tampering and replay. Keep Free Core independent of remote licensing and billing.

## Acceptance gates

A release must not be marked production-ready until all applicable gates pass:

- Catalog: exactly 10 domains and 1,000 unique, correctly linked subfunctions.
- Runtime: explicit payload and result contracts for every dispatch route.
- Integration: each required service is bound and contract-tested; unavailable adapters are clearly reported.
- Authorization: deny-by-default policy checks every action-capable call.
- Approval: high-impact actions require authenticated, scoped, unexpired human approval.
- Isolation: tenant/session/agent data boundaries are tested.
- Audit: decision and action records are attributable, tamper-evident, and retained under policy.
- Resilience: timeouts, retries, kill switches, backup, restore, and rollback are tested.
- AI security: adversarial tests cover prompt injection, tool misuse, memory poisoning, exfiltration, and privilege escalation.
- Operations: traces, metrics, alerts, incident procedures, and cost controls are available.
- Licensing: entitlement grants and actual implementation/readiness remain separate.
- Release: independent security review and documented risk acceptance are complete.

## Source and public guidance

- OWASP GenAI Security Project, Top 10 for Agentic Applications (2025): https://genai.owasp.org/2025/12/09/owasp-genai-security-project-releases-top-10-risks-and-mitigations-for-agentic-ai-security/
- Australian Cyber Security Centre, Careful adoption of agentic AI services: https://www.cyber.gov.au/publication/careful-adoption-of-agentic-ai-services
- Canadian Centre for Cyber Security, Careful adoption of agentic AI: https://www.cyber.gc.ca/en/guidance/careful-adoption-agentic-ai
- AWS, Inside an enterprise AI agent: a governed, observable loop architecture: https://aws.amazon.com/blogs/architecture/inside-an-enterprise-ai-agent-a-governed-observable-loop-architecture/
- ISACA, Cybersecurity Recommendations for Securing AI Agents (2026): https://www.isaca.org/resources/white-papers/2026/cybersecurity-recommendations-for-securing-ai-agents

## Work performed in this review

- Added bounded input validation to the external adapter invocation boundary.
- Added regression tests for adapter catalogue integrity, fail-closed unbound services, allowlisted method invocation, and malformed/oversized inputs.
- Added this evidence-based hardening plan.

## Verification status

The repository changes were written to `feature/omega-central-brain`. Tests were not executed by this review. No GitHub Actions were added or run. No production service was contacted. No claim of certification, penetration-test completion, or production readiness is made.
