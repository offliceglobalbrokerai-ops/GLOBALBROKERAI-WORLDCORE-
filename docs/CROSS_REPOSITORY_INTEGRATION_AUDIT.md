# GLOBALBROKERAI – Cross-Repository Integration Audit

**Audit date:** 2026-12-18  
**Scope:** source-tree and selected source/document review of the five identified repositories  
**Target integration branch:** `worldcore-development`  
**Status:** static source review; no tests, builds, deployments, or GitHub Actions were run.

## 1. Executive conclusion

The project does not need a ground-up rewrite. The repositories contain reusable implementations for a central platform kernel, identity and organization management, entity intelligence, supplier/buyer discovery, evidence provenance, human approvals, audit trails, and a specialized clinical-document integrity product.

They are not yet one integrated product. They use different runtimes, databases, authentication implementations, API conventions, and ownership boundaries. The recommended direction is a **modular platform with one control plane and separately deployable domain services**, not a single large code merge.

The main repository remains the canonical platform host. Foundation and Pico contribute domain capabilities through reviewed adapters and migration work. CDIL remains a separately governed specialist service.

## 2. Repository inventory

| Repository | Main role | Technology observed | Integration decision |
|---|---|---|---|
| `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-` | Main platform/kernel | Python 3.11+, FastAPI, SQLite, React, TypeScript, Vite | Canonical control plane and primary product |
| `offliceglobalbrokerai-ops/Z-klad-.0` | Foundation 1.0 business intelligence | Node.js 22+, Express, React, TypeScript, SQLite | Reuse domain model and selected UI/workflows; do not make a second identity authority |
| `offliceglobalbrokerai-ops/Pico` | Global Discovery Engine | Express, React, TypeScript, Node `node:sqlite`, Vitest | Reuse discovery, search, matching and ingestion as a bounded service/module |
| `Swixixle/CLINICAL-DOCUMENTATION-INTEGRITY-LAYER` | Clinical evidence integrity | Python, FastAPI, cryptography, SQLAlchemy/Alembic, SQLite/PostgreSQL | Keep as an independent specialist product/service; owner is a different GitHub account |
| `offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE` | Product and technical brief | Markdown documentation | Treat as requirements source, not executable application |

The CDIL repository is not under the `offliceglobalbrokerai-ops` owner. Any integration or code changes there require access and ownership coordination with `Swixixle`.

## 3. Existing capabilities and boundaries

### 3.1 Main WORLDCORE repository

Observed source includes:
- persistent module lifecycle and dependency metadata;
- capability declarations and application-level permission gates;
- event and audit journals, including a hash-linked kernel audit record;
- FastAPI application and SQLite persistence;
- account registration/login/session handling and organization membership APIs;
- AI provider abstraction and explicit local/provider selection;
- plugin manifests, package handling, integrity checks and tenant-scoped metadata;
- PICO descriptive analytics and intelligence records;
- commerce catalogue, feature entitlement metadata and jurisdiction registries;
- React/TypeScript dashboard and local/Termux scripts;
- extensive backend tests.

Important boundaries documented in the repository:
- plugin metadata and application-level grants do not provide OS process isolation;
- execution requires a separately configured and reviewed external sandbox supervisor;
- the tenant plugin gate is not itself a sandbox, and no public plugin invocation endpoint is exposed;
- MFA, some fine-grained authorization, provider streaming/retries, full PostgreSQL support, production deployment, monitoring and backup operations remain incomplete;
- roadmap's approximately 47% is an engineering estimate, not a test pass rate or production-readiness score.

### 3.2 Foundation 1.0

Observed capabilities include:
- dashboard and 90-item module registry;
- entity CRUD for companies, people, products, technologies, research institutions, investors and organizations;
- knowledge graph relationships;
- evidence and provenance states;
- opportunity pipeline and human approval center;
- SHA-256 linked audit events;
- bootstrap administrator and bearer-session implementation;
- Czech/English interface.

The README explicitly labels seeded entities, relationships, evidence and opportunities as synthetic demonstration data. External data connectors and autonomous AI agents are planned or in progress, not live integrations. The 90-module catalogue is not 90 completed modules.

Security review notes:
- the repository describes mandatory route-level RBAC enforcement as not yet complete;
- `resolveActor` in the API router can fall back to an `X-Actor` header or a default operator label. This must never be treated as authenticated identity or authorization;
- the session signing secret is generated ephemerally if `SESSION_SECRET` is absent, which can invalidate sessions across restarts or different processes. Production must require a stable secret from protected configuration;
- the API router needs a complete route-by-route authorization review before public exposure.

### 3.3 Pico / Global Discovery Engine

Observed capabilities include:
- global search, buyer and supplier lists/details;
- discovery ingestion and provenance metadata;
- explainable deterministic buyer-supplier matching;
- match explanation and persistence;
- graph, research and governance views;
- migrations and discovery tests.

The service uses a single SQLite connection shared by Foundation and Discovery inside the Pico repository. Its server entry mounts Foundation routes and Discovery routes on Express.

Integration/security notes:
- the server entry enables CORS globally and mounts API routers without a visible application-wide authentication middleware in that entry point. Confirm route-level protection before any network exposure;
- the project has no root README in the inspected tree, so deployment and operating instructions are incomplete;
- its Node/SQLite schema and IDs must not be copied directly into the Python/SQLite main platform without explicit migration and collision rules;
- its matching scores are decision support, not proof that a buyer or supplier is genuine or commercially available.

### 3.4 CDIL

Observed capabilities include:
- signed integrity certificates using ECDSA P-256 and SHA-256;
- canonical message handling and per-tenant hash chains;
- downloadable evidence/defense bundles;
- offline verification tools;
- evidence-deficit and deterministic scoring workflows;
- JWT tenant identity and role claims;
- FastAPI routes, database migration support and a substantial test suite.

Important limitations and security actions:
- trusted RFC 3161 timestamping is described as roadmap, not implemented;
- a development private key is present in the repository under `gateway/app/dev_keys/`. Treat it as compromised and never use it in production; rotate/revoke any related key material and remove the development key from distributable production builds;
- the authentication module contains a development fallback JWT secret. Production startup must fail closed if a strong secret/key configuration is absent;
- startup bootstraps development keys; production configuration must explicitly disable this path and use a managed key lifecycle;
- a cryptographic integrity certificate does not prove that the underlying clinical content is medically correct or automatically establish regulatory compliance.

### 3.5 Requirements repository

The product brief correctly distinguishes proposed requirements from implemented features. Keep it as a product requirements source and link each requirement to a module, implementation, acceptance test and evidence record.

## 4. Duplication map

| Capability | Main WORLDCORE | Foundation | Pico | CDIL | Decision |
|---|---|---|---|---|---|
| Identity / sessions | Implemented foundation | Bootstrap + sessions; RBAC incomplete | No central identity authority established | JWT tenant identity | WORLDCORE is canonical identity provider; CDIL trusts a mapped service identity |
| Organization / tenant context | Organization APIs and tenant-scoped areas | Not production-grade multi-tenant enforcement | Needs tenant-aware integration | Per-tenant data model | One canonical tenant ID and server-derived context |
| Entity registry | Intelligence records | Full entity CRUD | Discovery entities | Clinical actors/records are domain-specific | Canonical entity service with source-specific adapters |
| Evidence / provenance | Intelligence provenance | Evidence registry | Ingestion provenance | Cryptographic certificate evidence | Shared provenance contract; CDIL retains its own signed clinical evidence |
| Knowledge graph | Intelligence graph | Knowledge graph | Discovery graph | Not a general graph service | One graph API; preserve domain namespaces and evidence links |
| Buyer/supplier matching | Intelligence matching | Opportunities | Dedicated explainable matching | Not applicable | Pico matching becomes the specialized matching engine |
| Human approvals | Intelligence approvals | Approval center | Governance/relation approval | Human attestation | Shared approval workflow contract; separate clinical sign-off policy |
| Audit | Kernel and domain audit | Hash-chained audit | Audit events | Cryptographic ledger | Shared audit envelope; independent domain ledgers remain verifiable |
| Plugin marketplace | Plugin package/catalogue foundation | 90-module catalogue | Not core plugin runtime | Not applicable | WORLDCORE owns plugin lifecycle and marketplace |
| Payments/entitlements | Commerce catalogue and grants | Not canonical | Not canonical | Not canonical | WORLDCORE owns billing and entitlement state |

## 5. Target integration architecture

### Control plane — WORLDCORE

WORLDCORE owns:
1. global account identity and authentication;
2. organizations, membership and tenant context;
3. roles, permissions and feature entitlements;
4. module registry, plugin catalogue and lifecycle policy;
5. API gateway, versioning and service discovery;
6. billing, subscriptions and commercial catalogue;
7. audit correlation, operational health and administration;
8. locale, currency and jurisdiction metadata.

### Domain services

- **Discovery service:** entity ingestion, supplier/buyer search, matching, research and graph enrichment.
- **Foundation workflows:** evidence review, opportunity pipeline, human approval and governance UI, migrated to canonical platform services.
- **CDIL service:** separate clinical integrity boundary, signing keys, clinical evidence storage, certificate issuance and offline verification.

### Integration contract

All services should adopt a versioned API contract:
- versioned paths such as `/api/v1`;
- documented OpenAPI schemas;
- stable canonical IDs and explicit source IDs;
- tenant identity derived from verified server-side credentials, never trusted from a body/header supplied by an untrusted client;
- standard error envelope and request correlation ID;
- explicit idempotency for create/payment/ingestion operations;
- provenance fields: source, collection time, verification state, reviewer and evidence references;
- explicit data classification, retention and deletion rules;
- no silent paid-provider fallback and no unapproved external data transfer.

Do not force all services into one database immediately. First define canonical IDs and contracts, then migrate data with reconciliation reports and rollback plans.

## 6. Recommended integration sequence

### Phase 0 — security and baseline (blocking)
1. Confirm branch and repository ownership for all components.
2. Remove/rotate CDIL development key material and replace development JWT defaults with fail-closed production configuration.
3. Review Foundation route authorization and remove trust in `X-Actor` as an identity source.
4. Require stable `SESSION_SECRET` in Foundation production.
5. Review Pico CORS, authentication, tenant isolation and public route exposure.
6. Establish reproducible local test commands and record actual results. Do not treat authored tests as passed tests.

### Phase 1 — shared platform contracts
1. Define canonical Account, Organization, Tenant, Entity, Evidence, Relationship, Opportunity, Approval and AuditEvent schemas.
2. Define stable IDs and migration mappings for Foundation and Pico.
3. Publish OpenAPI contracts and a common API error format.
4. Establish server-derived tenant identity and route authorization.
5. Add contract tests and cross-service negative authorization tests.

### Phase 2 — merge business capabilities without duplicating infrastructure
1. Port or adapt Foundation's entity/evidence/approval workflows to WORLDCORE's canonical identity, tenant and audit services.
2. Port Pico's search/ingestion/matching into a bounded Discovery module or independently deployable service.
3. Replace duplicate identity, tenant, entity and audit implementations with adapters to canonical services.
4. Preserve synthetic data labels and do not silently promote demo records to verified production data.

### Phase 3 — CDIL integration
1. Keep CDIL separately deployable and independently secured.
2. Add an explicit service-to-service identity mapping and tenant mapping.
3. Expose only approved certificate status, evidence references and verification outcomes to WORLDCORE.
4. Do not move clinical note contents or PHI into the general platform.
5. Keep signing keys in a managed secret/key service and preserve offline verification.

### Phase 4 — commercial launch
1. Start with one narrow paid offer: verified supplier/buyer discovery and explainable opportunity matching for a defined business segment.
2. Run a small paid pilot with human review and measurable delivery criteria.
3. Offer Foundation-style evidence and opportunity monitoring as an add-on after the data workflow is reliable.
4. Offer plugin marketplace and enterprise integrations only after execution isolation, signing, support and billing are ready.
5. Treat CDIL as a separate specialist sales motion with its own clinical buyer, security review and contractual requirements.

Revenue is not guaranteed. Validate willingness to pay through customer interviews, paid pilots and renewal behavior before expanding the product scope.

## 7. Priority backlog

| Priority | Work item | Acceptance evidence |
|---|---|---|
| P0 | CDIL development key and JWT secret remediation | No development private key in production artifacts; production fails closed without managed key config |
| P0 | Foundation identity and route authorization | Every read/write route has explicit authz tests; no client-supplied actor identity grants trust |
| P0 | Pico API exposure review | CORS allowlist, authentication, tenant isolation and negative tests |
| P0 | Main plugin execution boundary | Reviewed OS sandbox, resource/network/filesystem limits, fail-closed tests |
| P1 | Canonical tenant and account contract | Cross-service identity and tenant contract tests |
| P1 | Canonical entity/evidence schema | Migration report, duplicate resolution and provenance preservation |
| P1 | Discovery adapter | Search, ingestion and matching contract tests against canonical entities |
| P1 | Common audit correlation | One request ID across services with independently verifiable domain records |
| P2 | Unified dashboard | Main UI displays Discovery, approvals, commerce and service health |
| P2 | Paid pilot packaging | Pricing, scope, customer onboarding, support and measurable outcome definition |
| P2 | Production operations | Backup/restore, monitoring, incident response, deployment and rollback evidence |

## 8. Test and release truth

This audit was a static review of repository trees and selected source/document files. It did **not** run Python tests, Node tests, frontend builds, security scans, deployments, or GitHub Actions. No claim is made that any repository currently passes its full test suite.

The main repository contains a GitHub Actions workflow file. It was not triggered or run as part of this audit. Preserve the project's explicit rule not to run GitHub Actions.

## 9. Final recommendation

Keep `GLOBALBROKERAI-WORLDCORE-` as the canonical product and control plane. Reuse Foundation for governance/evidence/opportunity workflows and Pico for discovery/matching, but unify identity, tenant boundaries, entity IDs, API contracts and audit correlation first. Keep CDIL independent and integrate it only through a tightly scoped service boundary after its development-key and JWT configuration risks are remediated.

The next engineering task should be the **P0 security and API-boundary remediation**, not adding more catalogue entries or speculative modules.
