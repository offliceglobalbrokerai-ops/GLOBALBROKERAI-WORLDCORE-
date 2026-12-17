# Capability and Authorization Model

**ID:** META-AUTHZ-001  
**Version:** 1.0.0  
**Status:** Proposed extension; current kernel grants are module-scoped

## 1. Purpose

Separate module capability grants from user, tenant and resource authorization. This prevents a module-level permission from being mistaken for permission for every user or organization.

## 2. Current implementation boundary

The inspected CapabilityPolicy maps a module identifier to a set of granted capability strings. Kernel.require_capability checks module existence, enabled state and explicit module grant.

That is a useful runtime control, but it does not by itself answer:
- which user initiated a request;
- whether that user belongs to the tenant;
- whether the user can access the target record;
- whether a workspace grant exists;
- whether a paid entitlement is active;
- whether an operation requires human approval.

## 3. Target decision inputs

A protected operation should evaluate:
- subject: user, service or agent identity;
- tenant and workspace context;
- action and capability;
- resource type and resource identifier;
- resource ownership and sharing grants;
- module state and module capability grant;
- entitlement and quota;
- data classification;
- risk level and approval requirement;
- policy version and decision timestamp.

## 4. Decision result

```json
{
  "schema": "worldcore.authorization-decision.v1",
  "decision_id": "opaque-id",
  "decision": "DENY",
  "reason_code": "TENANT_SCOPE_MISMATCH",
  "subject_id": "opaque-id",
  "tenant_id": "opaque-id",
  "action": "document.export",
  "resource_ref": "opaque-id",
  "policy_version": "1.0.0",
  "evaluated_at": "2026-01-01T00:00:00Z",
  "approval_required": false
}
```

Allowed decisions: ALLOW, DENY, REQUIRE_APPROVAL, STEP_UP_AUTHENTICATION. Missing or indeterminate policy inputs must not default to ALLOW.

## 5. Policy evaluation order

1. Authenticate subject.
2. Resolve tenant membership from trusted server state.
3. Validate workspace context.
4. Validate resource existence and scope.
5. Check role/relationship and resource grants.
6. Check module lifecycle and module-level capability.
7. Check entitlement and usage limits.
8. Evaluate risk and approval policy.
9. Record decision metadata.
10. Execute only if all required gates pass.

Entitlement does not grant resource permission. Module permission does not grant user permission. User permission does not override tenant boundaries.

## 6. Capability naming

Use namespaced action strings:
- `kernel.module.register`
- `kernel.module.enable`
- `runtime.start`
- `runtime.stop`
- `marketplace.listings.read`
- `marketplace.orders.create`
- `documents.export`
- `billing.refund.request`

Avoid broad wildcard grants. If wildcard support is ever introduced, it must be explicit, constrained and auditable.

## 7. Human approval

Require approval for high-impact actions such as:
- payment capture, refund or transfer;
- purchase/order commitment;
- contract acceptance;
- publication or external message dispatch at scale;
- destructive data operations;
- access-control changes;
- credential rotation or revocation;
- external account changes.

Approval binds to the exact operation, parameters, target and expiry. Material changes invalidate prior approval.

## 8. Audit requirements

Record subject, tenant, workspace, capability, resource reference, decision, reason code, policy version, correlation ID and approval reference. Do not record secret values or unnecessary sensitive payloads.

## 9. Migration plan

Phase A: keep current CapabilityPolicy unchanged and document its scope.

Phase B: introduce a separate application authorization interface used by API/domain operations.

Phase C: add tenant/workspace/resource policy adapters and entitlement checks.

Phase D: route high-impact operations through approval workflow.

Phase E: add policy simulation and regression tests.

Do not overload CapabilityPolicy with all identity and business authorization concerns.

## 10. Acceptance criteria

- Unknown subject and missing tenant context are denied.
- Cross-tenant resource access is denied.
- Module-level grant alone cannot authorize an end-user operation.
- Expired entitlement blocks paid capability without deleting user data.
- Approval is bound to the reviewed operation.
- Denials are auditable without exposing secrets.
