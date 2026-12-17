# Master Architecture

**ID:** META-ARCH-001  
**Version:** 1.0.0  
**Status:** Proposed target architecture

## 1. Product and system objective

GLOBALBROKERAI WORLD CORE is intended to provide a modular environment where individuals, professionals, teams and organizations can discover information, analyze choices, create outputs, collaborate and execute authorized workflows.

The platform is not one giant application. It is a set of bounded domains using shared platform services and versioned contracts.

Product promise:
- DISCOVER — find relevant information, providers, products and opportunities.
- ANALYZE — compare evidence, costs, risks and options.
- CONNECT — communicate and collaborate with people and systems.
- CREATE — produce documents, plans, software-related artifacts and learning content.
- ACHIEVE — execute approved work and verify outcomes.

These are product goals, not claims that all capabilities currently exist.

## 2. Architectural principles

1. **Modular monolith first:** retain a coherent deployable core while enforcing internal domain boundaries. Split services only when measured scale, isolation or team ownership justifies it.
2. **API and event contracts:** modules communicate through explicit interfaces, not direct access to one another's private tables or internal state.
3. **Deny by default:** every protected operation requires an explicit authorization decision.
4. **Tenant isolation:** all tenant-owned resources are scoped and checked server-side.
5. **Human control:** external, financial, legal, irreversible or otherwise sensitive actions require appropriate approval.
6. **Evidence provenance:** claims and research outputs retain source, timestamp, version and verification state.
7. **Cost-aware execution:** model calls, storage, compute, messaging and external APIs are metered and bounded.
8. **Free core integrity:** paid entitlements add capabilities or capacity; they must not silently corrupt or disable user-owned data.
9. **Operational honesty:** implementation, tests, verification and production deployment are separate lifecycle states.
10. **Incremental delivery:** build a small working vertical slice before implementing the full catalogue.

## 3. Five logical layers

### Layer A — Experience
Web and mobile interfaces, dashboards, workspaces, navigation, accessibility and localization.

### Layer B — Product domains
Search, collaboration, creation, marketplace, learning, personal experience, communication, research and opportunity workflows.

### Layer C — Shared platform services
Identity, authorization, trust, billing, entitlements, data governance, AI provider routing, agent control, integrations and audit.

### Layer D — Runtime and infrastructure
API application, kernel, plugin runtime, workers, persistence, queues, model adapters, observability and deployment configuration.

### Layer E — Cross-cutting governance
Security policies, privacy, audit, cost controls, release management, incident response, data retention and quality gates.

Governance is cross-cutting; Layer E is a conceptual view, not a single service that all calls must traverse.

## 4. META responsibility map

### META-001 — Product and platform module catalogue
Contains user-facing domains and reusable platform capabilities. Subdomains include workspace, personalization, dashboard, discovery, collaboration, documents, opportunity, project operations, automation, trust, finance, integrations, data intelligence, security/resilience, agents, marketplace, learning, personal world, communication, research and career/opportunity.

### META-002 — Intelligence Core
Interprets a request, resolves authorized context, plans work, routes capabilities, coordinates execution, verifies results and composes the response. It does not own every domain's business rules.

### META-003 — Knowledge Engine
Stores and retrieves sourced knowledge, evidence, provenance, freshness and conflict information. It must distinguish verified facts, supported claims, hypotheses, generated content and conflicting evidence.

### META-004 — Analysis and Decision Engine
Performs comparisons, scenarios, risk analysis and decision support. It provides explainable assumptions and uncertainty rather than presenting estimates as guarantees.

### META-005 — Task and Execution Engine
Coordinates tasks, dependencies, approvals, retries and completion validation. It does not bypass domain authorization.

### META-006 — AI Provider Ecosystem
Routes requests to local or optional external models according to capability, data policy, cost, latency and availability. Provider credentials remain server-side.

### META-007 — Security and Identity
Owns identity, authentication, authorization, session controls, tenant boundaries, secrets and privacy enforcement.

### META-008 — Monetization and API
Owns product catalogue, subscriptions, entitlements, usage metering, credits, API plans and billing integration. Entitlement checks are server-side.

### META-009 — Integration and Governance
Owns shared system contracts, component registration, compatibility rules, configuration governance, release policy and cross-domain operational controls. It must not duplicate domain-specific business logic.

## 5. System dependency rules

- Product domains may call shared services through published interfaces.
- Product domains must not write directly to another domain's private tables.
- Identity and authorization are mandatory for protected operations.
- Entitlement checks are separate from authorization: a paid plan does not grant access to another tenant's data.
- Trust results are evidence with scope and expiry, not a universal guarantee about a person or business.
- AI output is untrusted until validated for the operation that consumes it.
- Events carry references and metadata; sensitive payloads should remain in access-controlled storage.
- Dependency graphs must be acyclic at the component level. Cross-domain workflows should be orchestrated rather than implemented as circular service calls.

## 6. Request lifecycle

1. Receive and validate the request.
2. Authenticate the actor.
3. Resolve tenant and workspace context.
4. Authorize the requested action.
5. Check entitlement and resource budget where applicable.
6. Classify intent and data sensitivity.
7. Build a plan and identify dependencies.
8. Request human approval if required.
9. Execute through registered capabilities and bounded workers.
10. Validate outputs and side effects.
11. Record audit and usage information.
12. Return a result with provenance and partial-completion status where relevant.

## 7. Deployment strategy

Start with the existing Python/FastAPI application and current kernel. Keep domain modules internally separated and expose stable interfaces. Use PostgreSQL for shared deployments and preserve SQLite for local development where supported. The React/TypeScript frontend consumes versioned API contracts.

Do not introduce a message broker, Kubernetes, external vector database or paid cloud dependency until a concrete requirement and operational budget justify it. An in-process event abstraction may be sufficient for the first vertical slice, provided delivery semantics and future migration are documented.

## 8. Architecture decision records

Material decisions should be recorded with:
- context and problem;
- options considered;
- decision and rationale;
- security and privacy implications;
- cost and operational implications;
- migration path;
- owner and review date.

## 9. Non-goals for the initial delivery

- implementing every META catalogue entry;
- promising global coverage or real-time data without sources;
- building a general-purpose plugin sandbox from Python imports alone;
- claiming regulatory compliance without assessment;
- automating payments, contracts or external commitments without approval;
- creating a microservice per component.
