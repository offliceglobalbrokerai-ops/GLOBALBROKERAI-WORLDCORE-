# WORLD CORE X — Foundation Architecture (Canonical)

Status: architecture baseline for implementation and review. This document defines the target system boundaries; it does not claim that every service, adapter, security control or scale target is implemented.

## 1. Product and operating model

WORLD CORE X is one modular ecosystem for individuals, families, students, creators, businesses, institutions and software providers. It is not a single monolithic AI process. It is a product platform composed of independently testable domains behind versioned contracts.

Operating invariants:

1. Free Core is local-first and remains usable without billing, hosted infrastructure, a remote licence check or a paid AI provider.
2. Remote services, cloud storage, model providers, payments and integrations are opt-in adapters. No silent paid fallback is permitted.
3. OMEGA is the supervisory control plane. It coordinates policy-approved lifecycle and workflow operations; it does not bypass domain authorization or own domain data.
4. The kernel is a small trusted computing base: module lifecycle, capability decisions, event publication, configuration safety and durable kernel metadata. It does not execute arbitrary plugin code.
5. PICO is an intelligence and analytics domain service, not an authority for payments, identity, legal decisions or tenant permissions.
6. Every external or tenant-scoped operation is authenticated, authorized, attributable and auditable.
7. A catalogue entry, declared agent, pinned submodule or architecture diagram is not evidence of a running or production-ready feature.

## 2. Logical system map

```text
Clients
  Web / mobile / desktop / CLI / local Termux
                  |
         API Gateway / BFF
    authentication, rate limits, schemas
                  |
       OMEGA Supervisory Control Plane
   policy orchestration, lifecycle, workflows
                  |
   +--------------+-----------------------------+
   |              |              |              |
 Kernel       Domain Services   AI Runtime    Integration Hub
 registry     identity          orchestrator  connectors
 capabilities organizations    task queue    webhooks
 audit/events commerce          workers       plugin boundary
 config       jurisdiction      agent handlers provider adapters
   |              |              |              |
   +--------------+--------------+--------------+
                  |
        Persistence Interfaces
 SQLite local / PostgreSQL service / object store / queue
                  |
      Operations, telemetry and recovery
 health, audit export, backups, restore, quotas
```

The React/TypeScript frontend is a client of versioned APIs. It must not be a second source of authorization truth. Local CLI and Termux tools use the same domain contracts and permission checks as the UI.

## 3. Domain ownership and boundaries

| Domain | Owns | Must not own |
|---|---|---|
| Kernel | module metadata, dependency graph, capability policy, kernel events/config | customer business records, passwords, payment state, legal conclusions, arbitrary code execution |
| OMEGA | orchestration decisions, workflow state references, lifecycle coordination, operational policy | identity credentials, tenant business data, payment-card data, legal corpus |
| Identity & Access | accounts, password hashes, sessions, MFA/recovery, machine credentials | plugin execution or commercial entitlements |
| Organization & Tenant | organizations, memberships, roles, tenant ownership and sharing | global kernel authority |
| AI Runtime | task records, provider routing, model execution metadata, handler registry | credentials in prompts/logs, cross-tenant data access |
| Agent Runtime | approved handler definitions, durable jobs, leases, retries, quotas and execution results | unrestricted shell or network access |
| Plugin & Integration | manifests, signatures, versions, declared permissions, connector grants and isolated invocation requests | implicit trust or in-process execution of untrusted code |
| PICO Intelligence | analytical datasets, provenance, derived metrics and research outputs | authorization decisions or authoritative legal advice |
| Jurisdiction | versioned jurisdiction packs, sources, effective dates, review state and policy resolution | unsourced or automatically asserted legal advice |
| Commerce | catalogue, price books, orders, subscriptions, invoices, payment-provider references, entitlements | raw payment-card data or kernel access control |
| Storage & Files | user/tenant files, metadata, retention, export and deletion | cross-tenant sharing without explicit grants |
| Frontend | presentation, navigation, local interaction state | trusted identity, price, permission or entitlement decisions |

Domain services expose repository interfaces; business rules do not issue ad hoc SQL across another domain's tables. Cross-domain operations use explicit service contracts and, where required, durable events/outbox records.

## 4. Authority and request flow

1. A client submits a versioned API request.
2. The gateway applies request-size limits, schema validation, rate limits and authentication.
3. Identity resolves the principal. Tenant access derives allowed tenant scope from authenticated membership, never from an untrusted request field.
4. The target domain performs its own authorization and validates resource ownership.
5. OMEGA may coordinate a workflow, but each domain remains authoritative for its own state and rechecks authorization at the point of mutation.
6. The domain commits state and its audit/outbox record atomically.
7. Events are published after commit. Consumers are idempotent and tolerate duplicate delivery.
8. The API returns only data visible to the authenticated principal.

The kernel capability policy governs module-level permissions. It is not a substitute for user, organization or resource-level authorization.

## 5. Runtime and deployment profiles

### Local profile
- One process or a small number of local processes.
- SQLite as the default durable store.
- Local filesystem storage.
- AI provider disabled by default; Ollama is opt-in.
- Loopback-only API unless a strong administrator token is configured.
- No billing or cloud dependency.

### Single-host service profile
- Reverse proxy/TLS, explicit secrets injection and managed process supervision.
- PostgreSQL recommended for concurrent multi-user service operation.
- Durable queue and object storage adapters selected explicitly.
- Backups, restore drills, structured logs and health probes required.
- Plugin execution disabled unless an independently reviewed OS/container sandbox is configured.

### Regional / multi-region profile
- Stateless API and worker replicas.
- Tenant/region routing and residency policy.
- Regional data stores and explicit cross-region replication rules.
- Queue partitioning, backpressure, quotas, failover and disaster recovery.
- Measured load, recovery and isolation evidence required before capacity claims.

The target of eight billion potential users is a product/design ambition, not current measured capacity. No capacity claim is valid without reproducible load tests and published limits.

## 6. Persistence and transaction rules

- SQLite is the local reference implementation; production adapters must satisfy the same repository contract.
- Schema changes are versioned, forward-migratable and tested against fresh and upgraded databases.
- A state mutation and its audit/outbox record commit in one transaction.
- Events are emitted only after commit; a handler failure cannot roll back already committed state.
- Idempotency keys protect externally retried commands and webhook deliveries.
- Long-running work uses durable jobs, leases, fencing tokens, heartbeat renewal, bounded retries and dead-letter handling.
- Tenant task workers must apply the authenticated organization scope again at claim time; route-level ownership checks alone are not sufficient.
- Secrets are never stored in ordinary configuration, prompts, event payloads or logs.
- Tenant-owned rows and objects carry immutable owner/tenant scope. Repository access requires scope by default; unscoped administrative access is a separate audited interface.

## 7. Security baseline

- Deny by default at API, domain, kernel capability and plugin boundaries.
- Password hashing uses a reviewed password-hashing algorithm; sessions are revocable and expire.
- MFA and account recovery are explicit identity workflows.
- Tenant scope is derived server-side and enforced on every read, write, export, task, file, analytics and integration path.
- Admin and read-only machine tokens are distinct, scoped, rotated and never returned by APIs.
- Read-only API tokens must not expose task prompts, generated results, tenant files or other customer content; task content is restricted to the administrator API token until principal-scoped task APIs are used.
- All network-facing deployments use TLS; secrets come from environment or a secret manager.
- Plugin packages require manifest validation, integrity verification and explicit permissions.
- Untrusted plugin code runs only through an operator-configured OS-level sandbox with filesystem, network, syscall, CPU, memory, process and time limits. Application capability checks alone are not a sandbox.
- Audit trails are attributable and tamper-evident; protected external retention is required for stronger assurance.
- Threat modeling, dependency inventory/SBOM, vulnerability response and independent penetration testing are release gates.

## 8. AI and agent execution contract

- Providers implement a narrow provider interface and are selected explicitly.
- Provider credentials are injected at runtime and never persisted in task payloads.
- Agent roles are declarative metadata until a concrete, versioned handler is registered.
- Every handler declares input/output schema, capabilities, tenant scope, timeout, resource budget and idempotency behavior.
- OMEGA dispatches only approved handlers and cannot grant itself or a handler broader domain permissions.
- Durable jobs have queued/running/succeeded/failed/cancelled states, lease fencing and bounded retry policy.
- Human approval is required for irreversible, financial, legal, external-publication or high-impact actions.
- Model output is untrusted input and must be validated before it affects state or triggers tools.

## 9. API and event contracts

- APIs are versioned under `/api/v1` when introduced; existing routes remain compatibility surfaces until migrated.
- OpenAPI schemas are generated from the implementation and checked for breaking changes.
- Error responses use stable machine-readable codes and do not leak secrets or internal stack traces.
- Pagination, filtering, request limits and rate limits are mandatory for collection endpoints.
- Events use a versioned envelope: event ID, event type, schema version, occurred-at, actor, tenant scope, correlation ID and payload.
- Event consumers are idempotent; delivery is at-least-once unless a transport proves stronger semantics.
- Webhooks are signed, timestamped, replay-protected and retried with bounded backoff.

## 10. Repository and component integration

The main Python repository is the executable integration root. Git submodules are separately versioned source trees, not automatically integrated services. Each component must pass:
1. pinned commit and license/provenance review;
2. dependency and secret scan;
3. domain ownership and data-flow review;
4. API contract and identity/tenant integration;
5. isolated test suite and compatibility tests;
6. deployment and rollback plan;
7. explicit integration status update.

Until those gates pass, a component remains `linked_not_runtime_integrated`, `prototype`, `data_source_unverified` or another explicit non-production state. Do not silently import or execute submodule code.

## 11. Observability and lifecycle

Every service exposes liveness and readiness separately. Readiness reports dependencies without making the liveness endpoint depend on a database or external provider. Operational telemetry includes request IDs, correlation IDs, queue age, worker lease loss, retry counts, provider latency, error rates, storage health and audit-chain integrity. Sensitive values are redacted before logging.

Backups are encrypted, access-controlled and periodically restored in a test environment. Data export, retention and deletion are domain-owned workflows with audit evidence. Upgrade and rollback procedures are documented and exercised.

## 12. Architecture completion gates

The architecture baseline is considered implemented only when evidence exists for all applicable gates:

- [ ] Every API route is inventoried, authenticated and authorized.
- [ ] Tenant-owned reads/writes/tasks/files/exports have negative cross-tenant tests.
- [ ] Domain boundaries and repository interfaces are enforced in code.
- [ ] OMEGA workflow orchestration is durable, attributable and cannot bypass domain authorization.
- [ ] Kernel lifecycle and audit transactions pass fault-injection tests.
- [ ] Agent handlers are concrete, durable, bounded, idempotent and approval-gated where required.
- [ ] Plugin execution is disabled unless OS sandbox enforcement is verified.
- [ ] All external components have explicit integration status and contract tests.
- [ ] SQLite migrations and the production datastore adapter pass the same repository contract suite.
- [ ] Backup/restore, secret rotation, rate limits and operational recovery are tested.
- [ ] Full Python lint/tests and frontend typecheck/build pass in the supported environment.
- [ ] Security review and staged load tests support any production or scale claim.

## 13. Current repository reality

The repository already contains implementations for parts of kernel lifecycle/audit, OMEGA supervisory metadata, authentication, organizations, tenant access, commerce catalogue/accounts, jurisdiction governance, PICO analytics, plugin package metadata, task workers and a React frontend.

The following must not be represented as finished merely because the architecture specifies them: production multi-region infrastructure, eight-billion-user capacity, complete global legal coverage, a production OS sandbox, fully integrated submodules, a fully durable live agent fleet, complete payment processing, universal identity federation, and production certification.

This document is the single architecture reference for future implementation. Code, tests and operational evidence determine completion status; prose alone never raises implementation percentages.
