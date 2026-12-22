# OMEGA-OMNISHIELD-GENESIS

## Status

Foundation implementation in progress. This document and code establish the first governed control-plane contracts; they do not claim production isolation, autonomous operation, a completed 100-mechanism catalogue, a 15-year service guarantee, or G50 superiority. G50 remains `G50_NOT_PROVEN` until independently reproduced benchmarks exist.

## Leadership model

OMEGA is the single central security director: it owns security orchestration, prioritization, incident coordination, agent tasking, and the system-wide security picture. Specialist agents report through OMEGA. This is a clear operational chain of command, not unrestricted technical sovereignty.

OMEGA cannot grant itself capabilities, alter the security constitution, change root-of-trust material, bypass enforcement, approve its own releases, or directly execute privileged operations. Human ownership and independent approval authorities retain their defined powers. The deterministic policy/enforcement boundary remains outside the AI model and must be applied at the actual resource boundary.

## 15+ year design requirement

The system is designed for at least 15 years of intended maintainability, not a warranty of uninterrupted service. Stable versioned contracts, replaceable AI models, storage adapters, runtime adapters, cryptographic agility, exportable evidence, migration plans, and backward-compatibility windows are mandatory. No single model vendor, cloud provider, database, or hosting environment may be a permanent trust dependency.

## Initial package

- `contracts.py`: principal, capability, operation and decision contracts.
- `policy.py`: deterministic deny-by-default policy assessment.
- `authority.py`: independent approval quorum contract.
- `composition.py`: auditable mechanism registry with dependency checks.
- `runtime.py`: OMEGA director surface; observation and proposal only, no privileged execution.

## Stable API direction

The long-lived public contract is provider-neutral and versioned: Observe, Assess, Explain, Propose, Simulate, Verify, RequestApproval, Execute, Recover, Measure. Each operation receives typed, schema-validated inputs and emits typed, versioned outputs. The first implementation intentionally exposes only Observe, Assess, and Propose. Execute, Recover, and deployment operations remain outside this AI-facing package until a separately reviewed enforcement adapter exists.

## Security invariants

1. Deny by default when no current capability matches.
2. Capability is subject-, action-, resource-, and time-scoped.
3. Protected operations always require independent approval; a capability alone cannot authorize them.
4. OMEGA proposes but cannot self-approve or deploy.
5. A policy or root-of-trust change cannot be performed through the OMEGA API.
6. Approval quorum requires distinct trust domains; disagreement rejects or holds the change.
7. Model output, memory, imported documents, and plugin metadata are untrusted data.
8. The actual enforcement point must guard every path to the protected resource; library-level checks alone are not proof of non-bypassability.
9. Audit evidence must be tamper-evident and independently exportable before production certification.
10. A failed or unavailable policy authority must fail closed for protected operations.

## OMEGA Composition Engine

The registry accepts mechanism contracts with problem, inputs, outputs, dependencies, trust boundary, invariants, cost, threats, tests, evidence, version, and deprecation path. Registration is not activation. A candidate is not production-ready until duplicate/dependency checks, compatibility analysis, threat review, independent tests, and approval are complete. The target of 100 mechanisms is a research catalogue size, not a requirement to deploy 100 components.

## G50 measurement

For metrics where higher is better, relative improvement is (candidate - baseline) / baseline. For metrics where lower is better, improvement is (baseline - candidate) / baseline. Baseline selection must be fair, current, documented, and independently reproducible. Ceiling/floor metrics use absolute safety gates and are marked NOT_COMPARABLE to relative +50% where appropriate. Report confidence intervals, false positives, hardware, versions, threat model, dataset provenance, and failed runs. No aggregate score may conceal a critical regression.

## Implementation phases

1. Contracts, constitution, policy assessment and tests.
2. Real enforcement integration at protected resource boundaries.
3. Independent approval identities, cryptographic key separation and revocation.
4. Append-only/tamper-evident audit and evidence export.
5. Causal capability graph and impact analysis.
6. Shadow execution in a genuinely isolated disposable environment.
7. Composition catalogue and candidate ranking.
8. Independent G50 benchmark harness and generation lifecycle.
9. Recovery, migration and crypto-agility adapters.

No GitHub Actions are used. Local tests must be run in a supported environment and recorded exactly; unrun tests remain NOT RUN.
