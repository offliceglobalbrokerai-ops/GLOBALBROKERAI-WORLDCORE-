# WORLD CORE X — Global Data Model and Migration Blueprint

Date: 2026-12-18
Status: logical target schema and migration rules; not a claim that all entities exist in the repository.
Target branch: `worldcore-development`

## 1. Data architecture principles

- SQLite remains the default local database and Free Core storage.
- PostgreSQL is an optional production adapter, not a prerequisite for local use.
- Domain ownership is logical even if early deployments share one database file.
- Do not create a database per roadmap item or duplicate shared identity/tenant/authorization tables.
- Every tenant-owned record is scoped to an authenticated owner or organization.
- Tenant identifiers are derived and authorized server-side, never trusted solely from request bodies.
- Use additive, versioned migrations with explicit rollback/restore procedures.
- Store money as integer minor units plus ISO currency code; never use floating point for ledger amounts.
- Store timestamps in UTC; preserve the source timezone/locale only when required for the business meaning.
- Keep secrets, raw payment-card data and unnecessary health data out of ordinary domain tables.

## 2. Canonical shared entities

| Entity | Key fields | Purpose |
|---|---|---|
| accounts | account_id, normalized_email, status, created_at | Human account identity |
| account_credentials | credential_id, account_id, password_hash, changed_at | Credential metadata; never plaintext |
| sessions | session_id, account_id, token_fingerprint, expires_at, revoked_at | Session lifecycle |
| organizations | organization_id, legal_name, display_name, status | Business/institution workspace |
| memberships | membership_id, organization_id, account_id, role, status | User-to-organization access |
| invitations | invitation_id, organization_id, email_fingerprint, token_hash, expires_at, accepted_at | Controlled invitations |
| service_principals | principal_id, organization_id, credential_ref, status | Machine/service identity |
| permissions | permission_id, resource, action, scope | Canonical authorization vocabulary |
| role_bindings | binding_id, principal_id, role, scope_id | Role assignment |
| audit_events | event_id, actor_id, tenant_id, action, resource_type, resource_id, occurred_at, correlation_id, payload_digest | Attributed audit |
| module_registry | module_id, version, lifecycle_state, dependencies_json | Kernel module metadata |
| feature_catalogue | feature_id, release_state, description | Product capability catalogue |
| entitlements | entitlement_id, principal_id, feature_id, status, source_ref, valid_from, valid_until | Commercial access state, separate from readiness |

These are logical entities. Reuse existing tables where their semantics match; do not blindly create new copies.

## 3. Domain-owned entity families

### AI Workforce
- workforce_templates
- workforce_tasks
- workforce_task_steps
- workforce_runs
- workforce_approvals
- workforce_outputs
- workforce_usage_records

Each record must carry owner/tenant scope, creator, lifecycle status, provider/model selection where applicable, timestamps and correlation IDs. Secrets and provider credentials are references to protected configuration, not task payload values.

### Knowledge, memory and research
- knowledge_items
- knowledge_edges
- knowledge_sources
- memory_records
- memory_consents
- research_projects
- research_claims
- research_citations

Every fact/claim must preserve provenance, source timestamp, confidence or review status where meaningful, visibility scope and retention. User memory must be consented, editable and deletable under the applicable product policy.

### Tools and integrations
- connector_definitions
- connector_versions
- connector_installations
- connector_grants
- credential_references
- webhook_endpoints
- webhook_deliveries

Connector credentials are tenant-scoped secret references. Webhook delivery records need signature status, attempt count, next retry and terminal state. Never persist raw secrets in logs or ordinary settings.

### Business, marketplace and opportunities
- business_workspaces
- products
- listings
- publishers
- listing_reviews
- opportunity_records
- opportunity_matches
- partnership_records

Listings must distinguish draft, review, approved, sellable, suspended and retired. Matching must retain explainable reasons and must not promise income, employment or contract awards.

### Commerce and payments
- price_books
- quotes
- orders
- order_lines
- subscriptions
- payment_provider_refs
- payment_transactions
- payment_events
- invoices
- refunds
- disputes
- ledger_entries
- payouts
- entitlement_events

Use immutable financial ledger entries with balanced debit/credit semantics or a reviewed equivalent. Enforce unique idempotency keys and provider event IDs. Store only provider tokens/references, never raw card data. Payment success and entitlement activation are separate state transitions.

### Documents and intellectual property
- document_records
- document_versions
- document_access_grants
- contract_records
- contract_parties
- contract_obligations
- digital_assets
- asset_versions
- ip_licenses
- asset_provenance

Binary content belongs in an approved file/object storage adapter; relational rows hold metadata, content hash, storage reference, owner, classification and retention. Signed document state must retain signature provider evidence and timestamps.

### Security, risk and governance
- risk_signals
- risk_assessments
- fraud_cases
- security_incidents
- policy_versions
- policy_decisions
- governance_approvals
- access_reviews

Risk scores are signals, not proof. Store decision rationale, policy version, reviewer, appeal and disposition where applicable.

### Globalization and accessibility
- jurisdiction_profiles
- jurisdiction_rules
- jurisdiction_evidence
- locale_preferences
- currency_preferences
- accessibility_preferences
- regional_feature_availability

Jurisdiction records require version, source, owner, review status, effective interval and next review. Unknown status is not equivalent to allowed.

### Observability and launch
- service_metrics
- service_incidents
- release_records
- acceptance_evidence
- launch_regions
- launch_readiness_checks
- customer_feedback

Operational telemetry should avoid unnecessary personal data and use retention controls.

## 4. Standard columns and constraints

For tenant-owned mutable records, prefer:
- id: stable opaque identifier.
- tenant_id or owner_id: immutable scope, nullable only for explicitly global/system records.
- created_by and updated_by: authenticated actor references.
- created_at and updated_at: UTC timestamps.
- status: constrained lifecycle value.
- version: optimistic concurrency or immutable revision number where appropriate.

Use foreign keys, unique constraints and indexes that include tenant scope. For example, tenant-local business identifiers should be unique on (tenant_id, external_key), not globally. Cross-tenant relationships must be rejected unless a separately modeled, revocable sharing grant authorizes them.

## 5. Data classification and handling

| Class | Examples | Minimum handling |
|---|---|---|
| Public | published catalogue descriptions | integrity and publication review |
| Internal | operational configuration, non-secret metrics | authenticated staff access |
| Confidential | business records, contracts, customer data | tenant isolation, least privilege, export/delete controls |
| Restricted | credentials, payment tokens, health data, identity proof | dedicated secret/regulated storage, explicit access, encryption, strict audit and minimization |

Do not place passwords, bearer tokens, API keys, payment card numbers, CVV, private keys or raw health records in generic JSON settings or logs.

## 6. Migration policy

1. Inventory existing tables, database files, indexes, foreign keys and initialization paths.
2. Map each existing table to one canonical entity and owner.
3. Record whether each table is global, account-owned, organization-owned, derived or legacy.
4. Do not infer a tenant for legacy rows. Keep them explicitly unassigned until reviewed.
5. Add new columns/tables additively; use backfills only with deterministic, reviewable rules.
6. Add indexes and constraints after data validation.
7. Make migrations idempotent and versioned.
8. Back up before destructive or large migrations.
9. Provide rollback or forward-recovery instructions.
10. Test fresh install, upgrade from each supported schema version, interrupted migration and restore.
11. Do not expose a domain as public multi-tenant until migration and negative isolation tests pass.

## 7. SQLite and PostgreSQL compatibility

Use repository interfaces and parameterized SQL. Avoid SQLite-only assumptions in domain services. Define transaction boundaries explicitly. For PostgreSQL, review JSON types, locking, isolation level, timestamp semantics, generated IDs and concurrent idempotency. SQLite remains a supported local path; PostgreSQL adoption requires a separate adapter and migration verification.

## 8. Data lifecycle

Every domain must document purpose, lawful basis/consent where applicable, retention, export, deletion, backup expiry, legal hold and audit treatment. Deletion of a user-facing record may require tombstones or minimal audit references; never silently erase legally required financial records. Health data and other restricted categories require domain-specific review.

## 9. Current state and non-claims

The repository already has several SQLite stores and schema initializers across domains. This document does not assert that all the logical entities above have been implemented, unified into one physical database, or migrated. The first implementation task is an inventory and mapping, not a blind schema creation.
