# WORLD CORE X — Canonical Architecture

Date: 2026-12-18
Status: target architecture and consolidation decision; not proof of implementation or production readiness.
Target branch: `worldcore-development`

## 1. Architecture decision

WORLD CORE X is one product and one coherent domain model. The 50 roadmap areas are capabilities and product domains, not 50 independent backend services, databases, user tables, payment systems or authorization systems.

The implementation must extend the existing GLOBALBROKERAI-WORLDCORE repository. Preserve:
- Python and FastAPI service foundation.
- React, TypeScript and Vite frontend.
- SQLite as the default local database; PostgreSQL remains an optional deployment evolution.
- Local-first permanent Free Core.
- Explicit AI provider selection; no silent fallback to a paid provider.
- Opt-in external integrations and cost transparency.
- Existing kernel, identity, organization, audit, jurisdiction, commerce catalogue and tenant-scoped components where they satisfy reviewed contracts.

No rebuild as a parallel application and no duplicate identity, organization, entitlement, audit or plugin runtime is permitted without a documented architecture decision and migration plan.

## 2. Canonical bounded contexts

| Canonical context | Owns | Roadmap capabilities consolidated |
|---|---|---|
| Identity & Workspace | accounts, sessions, profiles, organizations, memberships, invitations, workspace preferences | 1–2, 17, 33 |
| Kernel & Module Runtime | module registry, lifecycle, dependencies, execution gateway, resource reservations | 10, 11, 18, 24, 29, 45, 49 |
| AI Workforce | worker definitions, tasks, orchestration, approvals, runs, cancellation, outputs | 3, 8, 9, 11, 14, 35 |
| Memory & Knowledge | user-authorized memory, knowledge records, graph edges, provenance, research sources | 13, 34, 46 |
| Tools & Integration | connectors, API clients, credentials references, webhooks, tool grants | 4, 22, 25 |
| Business & Marketplace | business workspaces, product catalogue, listings, publishers, opportunity records | 4–7, 14, 21, 26, 30–32, 36–38, 44 |
| Commerce & Payments | price books, quotes, orders, subscriptions, payment references, ledger, invoices, refunds, entitlements | 8, 16, 21, 42 |
| Data & Intelligence | PICO, customer/business intelligence, metrics, analytics, forecasts with evidence | 5, 13, 18, 34, 40 |
| Documents & Digital Assets | document storage metadata, contracts, versions, IP assets, licenses, provenance | 39, 41 |
| Security, Risk & Governance | authorization, policy, audit, risk signals, fraud cases, approvals, incident governance | 10, 19, 28, 43, 49 |
| Globalization & Accessibility | locale, language, currency formatting, jurisdiction packs, accessibility preferences | 1, 23, 38, 48 |
| Quality, Observability & Release | telemetry, SLOs, incident records, release gates, acceptance evidence | 18, 29, 45, 50 |
| Growth, Support & Launch | acquisition, onboarding, customer support, partner programs, launch regions and feedback | 9, 16, 26, 27, 30, 50 |
| Education, Family & Wellbeing verticals | learning, skills, family/community and health/wellbeing domain workflows | 6, 33, 47 |

The table is a capability map. It does not mandate a microservice per row. Start with modular monolith boundaries and extract independently deployable services only when measured scale, isolation, ownership or deployment needs justify the operational cost.

## 3. Shared platform foundations

All contexts reuse these canonical services and contracts:
1. Authenticated principal context derived by the server from the session or service credential.
2. Organization membership and tenant authorization.
3. Deny-by-default permission and capability policy.
4. Kernel module identity, lifecycle and dependency registry.
5. Shared audit journal and attributed event envelope.
6. Repository and migration conventions.
7. Product catalogue and separate implementation-readiness state.
8. Versioned jurisdiction metadata and review workflow.
9. Common API error, pagination, idempotency and correlation conventions.
10. Data classification, retention, export and deletion policies.

A module may own domain tables, but it must not invent another global user table, tenant authority, permission engine, audit journal, payment ledger or entitlement authority.

## 4. Canonical request and execution flow

1. Client sends a versioned API request.
2. Authentication middleware resolves the principal.
3. Authorization resolves the resource owner/tenant and checks membership and capability.
4. Jurisdiction policy evaluates only the capabilities requiring regional rules. Unknown or unreviewed commercial/regulatory configuration fails closed for that capability.
5. Domain service validates input and current lifecycle state.
6. Repository performs tenant-scoped transaction.
7. Consequential actions append an attributed audit event in the same transaction or through a durable transactional outbox.
8. Background work is queued with tenant, actor, correlation and idempotency context.
9. Worker rechecks authorization and policy at execution time.
10. Result and evidence are stored with provenance and visible status.

Free Core operations must not depend on billing, premium entitlement, hosted infrastructure or remote licence validation.

## 5. AI and plugin execution boundary

AI Workforce coordinates user-authorized work. A task approval is not blanket permission for every external side effect. Sending messages, making payments, signing contracts, changing accounts or publishing content requires explicit scoped authorization and execution-time checks.

Plugin manifests, archives and metadata are untrusted data. Registration and installation are not execution. Third-party code must not run inside the FastAPI process. Any future execution requires an independently reviewed OS sandbox with filesystem, network, syscall and resource restrictions, plus timeout, cancellation, supervision and audit. Application capability checks are not OS isolation.

## 6. Canonical lifecycle and readiness vocabulary

- PLANNED: accepted idea, not implemented.
- SPECIFIED: requirements and interfaces documented.
- IN DEVELOPMENT: source implementation underway.
- IMPLEMENTED: source exists and code review completed.
- TESTED: required automated tests executed and passed.
- VERIFIED: integration and acceptance evidence reviewed.
- PRODUCTION: deployed, monitored, supported and operationally controlled.

A catalogue item, UI card, database table, operator grant or authored test does not independently prove implementation readiness.

## 7. Data ownership and integration rules

- Identity owns account identity and session lifecycle.
- Organization owns organization and membership records.
- Each domain owns its business records and migrations.
- Authorization is centralized; domain services call it rather than duplicating role logic.
- Audit is append-oriented and shared; domain payloads contain only necessary metadata.
- Commerce owns commercial state; payment providers own sensitive payment credentials and card data.
- Jurisdiction owns versioned rule metadata and evidence references; legal review remains an explicit human process.
- Search, analytics and caches are derived projections, not authorities.
- Cross-context events carry event ID, schema version, actor, tenant, timestamp and correlation ID.
- Event consumers must be idempotent and must not infer authorization from event payload alone.

## 8. Global deployment evolution

Begin with a local single-node modular monolith. Evolve through explicit steps: PostgreSQL adapter and migrations, durable queue, object storage, cache/search, tenant/region partitioning, regional cells, controlled failover and measured capacity tests. No eight-billion-user capacity claim is valid until load, resilience, security and regional deployment evidence exists.

## 9. Current implementation boundary

The repository contains working foundations in selected areas, including kernel lifecycle and audit, account sessions, organization access, selected tenant-scoped APIs, PICO, plugin metadata/package handling, commerce catalogue and jurisdiction metadata. Existing documentation also records incomplete MFA, incomplete tenant isolation, missing OS sandbox enforcement, unfinished payment/entitlement lifecycle and absent verified production operations.

This architecture is the consolidation target. It does not reclassify those incomplete areas as complete.
