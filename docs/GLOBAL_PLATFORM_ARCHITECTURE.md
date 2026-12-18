# WORLD CORE X — Global Platform Architecture

## 1. Product objective

WORLD CORE X is intended to serve individuals, businesses, institutions, software platforms and their customers across all countries and jurisdictions. The long-term design target is up to approximately eight billion human identities plus organizations, service accounts, integrations and machine identities.

This is a capacity and product-design objective, not a claim that the current repository, deployment or infrastructure can already serve that scale. Capacity must be demonstrated through staged load tests, resilience exercises, security reviews and regional deployment evidence.

The platform must not assume one country, one language, one currency, one legal system, one cloud provider or one customer type.

## 2. Global design principles

- One coherent product and domain model with independently deployable services and regional infrastructure.
- Local-first Free Core remains usable without billing, hosted services or remote licence checks.
- Paid features are additive; non-payment must never disable or degrade Free Core.
- Every organization and individual controls access to their own data.
- Tenant isolation is enforced server-side at every API, job, file, export, plugin, analytics and integration boundary.
- Jurisdictional rules are explicit, versioned, testable policy modules; no single global rule overrides mandatory local law.
- Data residency and retention are configurable according to applicable law and customer contract.
- External integrations are opt-in, least-privilege, auditable and cost-transparent.
- Regional outages must not silently expose data or cause unauthorized cross-region processing.
- APIs and data formats must support portability, export and controlled deletion.

## 3. Customer and identity model

The product supports distinct principal types:
- Individual human account.
- Business or legal-entity organization.
- Public institution or non-profit organization.
- Software platform / integration client.
- Service account and machine identity.

An authenticated human may belong to multiple organizations with different roles. Organization membership is not the same as identity, and organization identifiers supplied by a client are never trusted without server-side membership authorization.

Identity lifecycle requirements:
- Verified registration and recovery flows.
- MFA and optional enterprise identity federation.
- Session revocation, device/session visibility and risk-based controls.
- Organization invitations with verified acceptance and expiring tokens.
- Roles and fine-grained permissions with least privilege.
- Account export, closure and legally required retention handling.
- Separate credentials and scopes for machine-to-machine clients.

## 4. Tenant and data isolation

Every tenant-owned record must carry an immutable tenant/owner scope or be accessed through a repository that enforces the scope. Tenant scope must be derived from authenticated identity and authorized membership, never trusted from request payloads.

Isolation must cover:
- Relational records, graph edges and search indexes.
- Uploaded files, object storage, exports and backups.
- Plugin declarations, packages, configuration, secrets and runtime grants.
- AI tasks, prompts, outputs, memory and provider credentials.
- Events, audit records, analytics, caches and background queues.
- Billing accounts, invoices, usage and entitlements.
- Webhooks, API keys, integrations and support access.

Cross-tenant access is denied by default. Cross-tenant sharing is an explicit, revocable, auditable relationship. Support and operator access require scoped, time-limited authorization and audit trails.

The existing repository documents partial tenant isolation. Do not expose legacy unscoped routes as a public multi-customer API until each domain is migrated and tested.

## 5. Jurisdiction and localization engine

Jurisdiction is a policy-resolution layer, not a hard-coded country switch. It must support:
- Country, subnational region and applicable cross-border context.
- Versioned rules with effective dates, source references, review status and responsible owner.
- Privacy, data residency, retention, consumer rights and data-transfer controls.
- Business registration, tax and invoicing configuration where applicable.
- Financial, trade, sanctions and sector-specific restrictions where applicable.
- Local language, locale, time zone, calendar, number format and currency.
- Conflicts between customer configuration and mandatory law, resolved by policy precedence and legal review.

A jurisdiction pack is not legal advice or proof of compliance. Every pack requires qualified local review, documented provenance, test cases and a release process. Unsupported or uncertain jurisdictions must fail safely and clearly rather than inventing a rule.

## 6. Global commercial system

The commercial domain must be separate from core identity and Free Core access. It includes:
- Product and module catalogue.
- Plans, price books, currencies, tax treatment and regional availability.
- Quotes, orders, subscriptions and renewals.
- Customer billing profiles and payment-provider references.
- Invoices, credits, refunds and payment status.
- Usage metering, quotas and cost controls.
- Signed, auditable entitlement grants.
- Cancellation, downgrade, grace-period and dispute workflows.
- Partner, reseller and enterprise contract models.

The platform must not store raw payment-card data. Payment processing is delegated to approved providers through explicit integrations. Provider availability and legal eligibility vary by jurisdiction.

A successful payment is not by itself authorization to use a feature. The backend verifies a valid commercial entitlement and the feature's implementation/readiness state. A catalogue entry or operator grant is not evidence that a service is implemented or production-ready.

## 7. Product packaging

Potential product families:
- WORLD CORE X Free Core.
- Personal workspace.
- Business workspace and collaboration.
- Enterprise governance and administration.
- PICO Intelligence and analytics.
- AI orchestration and approved agents.
- Integration and API services.
- Plugin marketplace and publisher tools.
- Global trade and business intelligence.
- Security, audit and compliance tooling.

Each package must define target customer, exact feature scope, dependencies, limits, support level, data processing, regional availability, price basis and cancellation/export behavior. Prices are commercial decisions and must not be hard-coded into authorization logic.

## 8. Platform and integration ecosystem

Integration requirements:
- Versioned public APIs and documented schemas.
- OAuth/OIDC or scoped service credentials where appropriate.
- Webhooks with signatures, replay protection and delivery retry policy.
- Rate limits, quotas, idempotency and abuse controls.
- Connector review, permission declaration and data-flow disclosure.
- Per-tenant credentials and secret isolation.
- Connector health, audit and revocation.
- Sandboxed plugin execution before any untrusted code is run.

A connector catalogue must distinguish available, beta, planned and retired integrations.

## 9. Global scale and regional operations

The architecture must be able to evolve from a local single-node installation to regional and multi-region deployments. Scale strategy:
1. Establish service boundaries, stateless API processes and durable data contracts.
2. Add PostgreSQL or another reviewed production datastore and schema migrations.
3. Add object storage, queueing, cache and search as independently scalable services.
4. Partition workloads by tenant and region with explicit routing and residency policy.
5. Introduce regional cells with health checks, isolation and controlled failover.
6. Test horizontal scaling, hot tenants, noisy-neighbor controls and backpressure.
7. Test backups, point-in-time recovery, restore drills and disaster recovery.
8. Conduct staged load tests with published assumptions and measured results.

Do not claim eight-billion-user capacity based on database row counts or architecture diagrams. Publish measured limits for concurrent sessions, requests per second, storage, queue throughput, recovery objectives and regional failure behavior.

## 10. Security, privacy and trust

Minimum production gates:
- Threat model and secure development review.
- MFA, secure recovery and session lifecycle.
- Authorization tests for every tenant-owned operation.
- Encryption in transit and at rest with managed key rotation.
- Secret management and no secrets in logs or source control.
- Immutable or tamper-evident audit trails.
- Data minimization, retention, deletion and export controls.
- Vulnerability management, dependency inventory and software bill of materials.
- Incident response, security contact and breach procedures.
- Independent penetration test before broad commercial launch.

## 11. Free Core compatibility contract

The existing Free Core remains permanent, local-first and independent of billing:
- No payment required to use Free Core.
- No mandatory remote licence validation.
- No automatic paid-provider fallback.
- No forced hosted runtime.
- Local data remains exportable.
- Premium cancellation does not delete or lock Free Core data.
- Premium gates are enforced server-side and never by hiding UI alone.

Every commercial implementation must include regression tests proving these invariants.

## 12. Delivery stages and acceptance gates

### Stage A — inventory and safety
- Inventory all routes, tables, files, background jobs and plugin surfaces.
- Classify each resource as global, user-owned, organization-owned or public.
- Map every existing unscoped route and prevent public multi-tenant exposure.
- Preserve Free Core behavior.

### Stage B — identity and tenant foundation
- Bind memberships to verified accounts.
- Complete invitation and MFA lifecycle.
- Enforce tenant scope in every domain and add negative cross-tenant tests.
- Add audited, scoped operator access.

### Stage C — product and commercial foundation
- Define product catalogue, plans, price books and feature dependencies.
- Implement customer billing profile and provider-neutral payment interface.
- Implement signed entitlement lifecycle and server-side gates.
- Add invoice, cancellation, refund and usage records.
- Keep payment provider integration optional and jurisdiction-aware.

### Stage D — jurisdiction and integrations
- Define jurisdiction pack schema, provenance and approval workflow.
- Implement locale/currency/time-zone layers.
- Add connector SDK, OAuth/scoped credentials, webhooks and review controls.

### Stage E — regional production scale
- Introduce production database, queues, object storage and regional cells.
- Add observability, SLOs, backups and disaster recovery.
- Run staged load and penetration tests.
- Publish measured capacity and limitations.

## 13. Current repository reality

The repository already has a permanent Free Core catalogue and an optional Premium feature catalogue. Its own documentation says the Premium catalogue is not a payment system and listed Premium features are planned. Tenant isolation is implemented for selected domains but remains incomplete in other domains. The current roadmap reports no verified production deployment or operations workflow.

Therefore:
- Do not market planned catalogue items as available services.
- Do not enable multi-customer public deployment until tenant isolation is complete.
- Do not claim global legal compliance or eight-billion-user capacity without evidence.
- Build incrementally in a development branch and validate each milestone without automatically running GitHub Actions.

## 14. Definition of done

A capability is commercially sellable only when its scope is documented, implementation is present, server-side authorization is enforced, tenant boundaries are tested, operational costs and data handling are disclosed, relevant jurisdictional review is complete, support and recovery are defined, and release evidence is recorded.
