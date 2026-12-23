# Kernel Completion 01 — Identity, Tenant Isolation and Capability Security

**Purpose:** establish the security authority for every module lifecycle and execution operation.
**Existing implementation:** `worldcore/kernel/capabilities.py`, `runtime.py`, `store.py`, tenant-aware execution records, API and authorization tests.
**Completion status:** design and acceptance contract. This document does not claim that every API boundary or cross-process control has passed verification.

## 1. Non-negotiable invariants

1. Every request has one authenticated principal and one canonical tenant/workspace context.
2. Principal, tenant, organization and role are derived from trusted server-side identity/session state. Request-body identifiers are selectors only and must be checked against that context.
3. No capability is granted implicitly. Unknown capabilities and unknown module identities are denied.
4. A module must be registered and enabled before it can request an operation.
5. Authorization is checked at the point of use, not only when a module is installed or enabled.
6. Tenant A cannot read, execute, cancel, inspect or mutate Tenant B's records.
7. Kernel configuration is not a credential store. Secrets, tokens and private keys belong in a separate secret-management boundary.
8. Revocation must prevent new work and signal/cancel active work where technically possible.

## 2. Canonical security identities

- **Principal:** authenticated user or service identity; immutable internal ID.
- **Tenant:** customer/workspace isolation boundary.
- **Organization:** legal/business grouping; membership and role do not replace tenant authorization.
- **Device/session:** authenticated client context, including session expiry and revocation.
- **Module:** canonical module ID and immutable version.
- **Capability:** namespaced operation such as `plugin.execute`, `storage.read` or `calendar.write`.
- **Execution:** one immutable request fingerprint owned by one tenant and module.

All IDs must be validated, bounded, normalized once and compared canonically. Reject whitespace variants, path separators, Unicode confusables where identifiers are security-sensitive, overlong values and ambiguous aliases. The kernel tenant boundary now accepts only 1–128 character ASCII identifiers beginning with an alphanumeric character and continuing with alphanumerics, dot, underscore, colon or hyphen; module and capability identifiers are validated before tenant authorization lookup. Do not silently normalize two different security identities to the same value after persistence.

## 3. Authorization decision contract

Every privileged operation must evaluate a structured context:

```text
AuthorizationContext:
  principal_id
  tenant_id
  organization_id? 
  session_id
  module_id
  module_version
  capability
  resource_id?
  request_id
  device_context?
  policy_version
```

The decision is one of `allow`, `deny` or `require_confirmation`, with a stable reason code and audit correlation ID. Denials are the default for missing, malformed, stale or contradictory context. Do not reveal whether another tenant's resource exists.

Policy checks include:
- principal authentication and session validity;
- tenant membership and organization role;
- module registration, enabled state and approved version;
- explicit capability grant;
- resource ownership/tenant binding;
- current module risk and policy restrictions;
- confirmation and approval requirements for sensitive operations;
- current revocation state.

## 4. Capability lifecycle

Capabilities are explicit grants bound to a module and, in the completed security layer, constrained by tenant and policy context. Grant, revoke and revoke-all are auditable state changes. Duplicate grants are idempotent. Revoking a grant invalidates cached authorization decisions and blocks subsequent execution requests.

A grant is not proof of OS isolation, provider approval, user consent or safe package code. It only answers whether the kernel policy permits a named operation at its application boundary.

Compatibility requirement: the current `CapabilityPolicy` is module-oriented. Before multi-tenant production execution, either extend persisted grants with tenant/issuer metadata through a reviewed additive migration or enforce a rigorously tested tenant-aware policy wrapper that cannot be bypassed by direct gateway calls. Do not infer tenant isolation from a tenant_id field being present in an execution payload.

## 5. Tenant isolation at every layer

Isolation must be enforced in:
- HTTP route dependencies and service methods;
- module registry visibility where tenant-owned modules exist;
- capability grant lookup and mutation;
- execution create/get/list/cancel/recovery;
- event subscriptions and event payload routing;
- resource quotas and worker admission;
- plugin installation, configuration and data access;
- audit queries and exports;
- logs, metrics, traces and error messages.

Every tenant-owned database row must carry a tenant key or reference a parent whose tenant is verified in the same transaction. Queries must include the authenticated tenant predicate. Avoid global lookup followed by a late ownership check when the lookup can leak identifiers or timing information.

## 6. Revocation and active work

When a capability is revoked, a module is disabled, a session expires or a tenant is suspended:
1. persist the revocation first;
2. invalidate authorization caches;
3. prevent new execution admission;
4. identify active executions by tenant/module/capability;
5. request cancellation through the execution supervisor;
6. persist the resulting state and audit the outcome;
7. report any process that could not be terminated.

Cancellation is best effort on platforms without process-tree containment. A revocation event does not prove that a hostile child process has stopped; production readiness requires OS-level containment evidence.

## 7. Data and secret boundaries

Kernel metadata may hold IDs, versions, non-secret settings, policy references, execution metadata and audit events. It must not hold OAuth access tokens, passwords, API keys, private keys, payment credentials or raw authentication headers. Secret references must be opaque and resolved only by a dedicated secret service with tenant and service identity checks.

Logs must redact credentials, authorization headers, message bodies, private screen text and sensitive payloads. Audit records should retain action, actor, tenant, resource reference, decision, timestamp and correlation ID rather than unnecessary raw content.

## 8. Required tests

- unauthenticated, expired and revoked sessions are denied;
- forged tenant/organization/user IDs cannot cross boundaries;
- viewer/member/admin role matrix is enforced at API and service layers;
- capability absent, unknown, revoked or stale is denied;
- disabled/unregistered module cannot execute;
- same module ID in two tenants does not share grants or data;
- execution get/list/cancel/recovery is tenant-scoped;
- event subscribers cannot receive another tenant's private events;
- revocation prevents new admission and requests active cancellation;
- audit records actor, tenant, resource and decision without secrets;
- configuration rejects nested secret-like keys and credential-shaped values;
- error responses do not disclose foreign resource existence.

## 9. Completion gates

This chapter is complete only when all security-sensitive routes derive context from authenticated identity, all persistence operations are tenant-scoped, direct service calls cannot bypass policy, and the full adversarial tenant matrix passes. A module-level capability unit test alone is insufficient.

No cloud identity provider or paid service is required for the Free Core. External identity federation may be optional, but local account/session security and tenant enforcement must remain operational offline.
