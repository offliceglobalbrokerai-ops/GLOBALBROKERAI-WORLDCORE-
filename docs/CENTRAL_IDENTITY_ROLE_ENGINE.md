# Central Identity & Role Engine — Part 1

## Scope

This implementation establishes platform-wide role definitions, persistent assignments,
permission resolution and role-change audit records. It deliberately keeps platform roles
separate from organization membership roles: an organization owner or administrator does
not gain platform-wide authority.

## Built-in roles

| Role | Authority |
|---|---|
| `platform_admin` | Platform role administration, policy/settings management and audit access |
| `security_auditor` | Read-only role catalogue and security audit access |
| `support_operator` | Limited account lookup and support response permissions |
| `standard_user` | Own-account read/update permissions |
| `service_identity` | Its own service identity permission |

Unknown roles and permissions are denied. Role grants are idempotent. Role revocation takes
effect on the next permission check. The last platform administrator cannot be revoked.

## Initial administrator provisioning

`PlatformRoleService.bootstrap_first_admin(user_id)` is a trusted installation-only
operation. It succeeds only when no platform administrator exists, assigns the role to the
same user ID supplied as actor, and cannot be used again once an administrator exists.
It must not be exposed through an unauthenticated or ordinary public API endpoint.
Production provisioning must bind this operation to an authenticated installer or a
controlled local administrative procedure.

## Persistence and audit

Assignments and role-change audit events are stored in SQLite in the application's database.
The audit event records actor, subject, role, action and timestamp; it does not store secrets.
The service does not cache permissions, so revocations are visible immediately.

## Boundaries and remaining integration

This is platform-role infrastructure, not yet a complete global policy decision point.
It does not replace organization membership checks, tenant predicates, module capabilities,
or endpoint authorization. The next integration stage must make each protected route and
service require the relevant permission while preserving tenant and resource ownership checks.
