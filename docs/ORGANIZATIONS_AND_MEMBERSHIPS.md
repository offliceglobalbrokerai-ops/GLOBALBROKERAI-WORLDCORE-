# Organizations and memberships

## What is implemented

`worldcore.organizations.OrganizationStore` provides a local SQLite registry for:
- organization creation and lookup;
- creator membership with the initial `owner` role;
- membership addition, listing, role changes and removal;
- user-to-organization lookup;
- role validation and a transactional invariant that prevents demoting or removing the last owner.

Supported registry roles are `owner`, `admin`, `member` and `viewer`. New memberships cannot self-assign the owner role; ownership must be transferred by changing an existing member to owner first.

## Important security boundary

This is a persistence layer, not an organization authorization system. User IDs are opaque identifiers supplied by the caller; the account authentication service now exists separately, but identities are not yet bound to memberships, invitations are not verified, callers are not authorized by organization role, and existing task, PICO, Intelligence or plugin data is not isolated by organization. It is not exposed as public API routes in this milestone.

Do not expose organization mutation operations to untrusted clients until verified identity, administrator authorization, invitation acceptance, tenant-scoped data access and audit logging are implemented. Existing WORLDCORE endpoints remain outside this registry and must not be described as tenant-isolated.

## Storage

The registry shares the configured SQLite database file and creates `organizations` and `organization_members` tables with foreign keys and an index for user membership lookup. It requires only Python's standard library and adds no paid service or external dependency.

## Next steps

1. Connect memberships to authenticated user identities.
2. Add organization-scoped authorization dependencies to API routes.
3. Add tenant IDs to domain records through reviewed migrations.
4. Add invitation lifecycle, audit history and organization deletion policy.
5. Add cross-tenant isolation regression tests before enabling multi-tenant deployment.
