# Sprint 31 — integration review before production promotion

## Scope and evidence

This is a source-level review based on the current branch's `worldcore/app.py`,
`docs/ARCHITECTURE.md`, `docs/TENANT_ISOLATION.md`, `docs/FREE_CORE.md`
and `pyproject.toml`. It is not a complete audit of every service implementation.

The staging modules are prototypes. They must not be copied into production
packages until their persistence, tenant authorization, audit, API ownership,
migration and regression contracts have been reviewed.

## Existing services to reuse

The current application imports and wires existing services for:

- identity/authentication: `worldcore.auth.AuthService` and auth rate limiting;
- organizations and access: `OrganizationStore`, `OrganizationAccessService`,
  `TenantAccessService`;
- business: `BusinessOSStore`, `BusinessFinanceStore`,
  `BusinessSalesStore`, `CustomerRelationshipStore`, `ProjectWorkStore`;
- commerce: `CommerceAccountStore`, commerce catalog, enquiries and pricing;
- regional/jurisdiction: `CurrencyRegistry`, `JurisdictionRuleRegistry`,
  jurisdiction governance and access control;
- kernel, plugin metadata and tenant plugin package/runtime policy.

These are existing integration points, not proof that every associated feature
is complete or production-ready.

## Staging module disposition

| Staging module | Existing overlap / dependency | Required action before promotion |
|---|---|---|
| business/workflow.py | Business OS, sales, CRM and project services | Map states to existing records; do not create a second CRM or pipeline store. |
| commerce/payment_events.py | Commerce and finance services | Define a verified provider webhook boundary, durable event inbox, unique idempotency key and atomic posting. |
| marketplace/catalog.py | Existing commerce catalog | Determine whether marketplace listings are a distinct domain; reuse shared product identifiers and avoid duplicate catalog truth. |
| regional/profiles.py | Currency registry and jurisdiction governance | Source country rules from governed registries; never treat a static profile as legal approval. |
| education/progress.py | No education service confirmed in the inspected app imports | Add tenant-scoped persistence, learner consent and age-appropriate controls before integration. |
| creator/publishing.py | No creator publishing service confirmed in inspected imports | Add durable storage, rights/consent checks, moderation audit and tenant authorization. |
| developer/webhooks.py | API/developer infrastructure needs confirmation | Add secret rotation, timestamp/replay protection, endpoint ownership, delivery retries and audit. |
| integration/finance_events.py | Business finance and commerce | Connect through a durable outbox/inbox and idempotent ledger adapter; never post directly from an untrusted request. |

## Cross-cutting blockers

1. **Persistence:** several staging services are in-memory. Production state must use
   the existing database/migration conventions and survive process restart.
2. **Tenant isolation:** tenant identity must come from authenticated server-side
   context, not a caller-supplied tenant identifier alone. Every read/write must
   enforce the authorized organization.
3. **Transactions:** multi-record changes and event processing need atomic database
   transactions, uniqueness constraints and rollback tests.
4. **Audit:** sensitive state transitions need actor, tenant, timestamp, reason and
   correlation identifiers without logging credentials or secrets.
5. **Concurrency:** version checks must be enforced atomically by the repository,
   not only checked in Python before a save.
6. **Payment trust:** a boolean supplied by application code is not proof of a
   provider signature. Signature verification must occur in a trusted adapter
   using a provider-specific canonicalization contract.
7. **Webhook replay:** HMAC alone does not prevent replay. Validate signed timestamps,
   enforce a bounded tolerance and persist provider event IDs uniquely.
8. **Packaging:** `pyproject.toml` currently discovers `worldcore*`; the
   `staging*` package is deliberately excluded from the built distribution.
9. **Compatibility:** current package requires Python 3.11+. Confirm this against
   the target Ubuntu release and exact interpreter before testing.
10. **Evidence:** no staging test result is considered verified until executed on
    the exact commit and its full output is retained.

## Promotion sequence

1. Inventory the existing service and schema that owns each domain.
2. Choose one canonical data owner per entity; document API and event contracts.
3. Add or extend migrations using the repository's existing migration mechanism.
4. Implement tenant-aware repository methods with atomic version/idempotency checks.
5. Integrate service methods through existing application dependencies and routers.
6. Add unit, API, tenant-isolation, migration, rollback and regression tests.
7. Run the full local test suite.
8. Run the documented Ubuntu verification on a clean candidate checkout.
9. Promote only after review and explicit release approval.

No production files were modified by this review. No routes were registered and no
staging module was activated by the application.
