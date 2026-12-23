# Tenant & Organization Access Engine X — Part 2

## Implemented contract

`TenantAccessService.resolve(organization_id, user_id, minimum_role)` treats the
organization ID as a selector, not proof of access. It resolves the user's current
membership through `OrganizationAccessService` and returns an immutable context.
The context exposes `tenant_id` as the canonical alias for existing tenant-scoped stores.

## Role permissions

| Organization role | Tenant permissions |
|---|---|
| owner | read, write, member read/manage, settings manage, audit read |
| admin | read, write, member read/manage, settings manage, audit read |
| member | read, write, member read |
| viewer | read |

`authorize_resource` requires both a matching `tenant_id` on the resource and the
permission granted by the context's membership role. Missing, empty, malformed or
foreign tenant metadata is denied. `resolve_many` resolves only current memberships,
rejects duplicate IDs, and caps a request at 100 organizations.

## Security boundaries

A `TenantContext` is a trusted internal value only when created from an authenticated
principal by the service. Callers must never construct it from untrusted request fields.
HTTP handlers must derive `user_id` from the authenticated session, then call
`resolve`; they must pass the returned tenant ID to every tenant-scoped store query.
The service does not make an unscoped database query safe by itself.

## Integration still required

The existing API has multiple domain stores and routes. Each tenant-owned route and
background worker must be audited and wired to this resolver and to tenant-filtered
persistence methods. This commit does not claim that every route is already protected.
