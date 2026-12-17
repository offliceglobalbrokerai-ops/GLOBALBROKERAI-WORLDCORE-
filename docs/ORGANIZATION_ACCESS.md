# Authenticated organization access

The OrganizationAccessService connects authenticated account IDs to the existing SQLite organization registry. It provides role checks, invitation tokens, membership changes and an organization audit trail.

## Roles
- owner: full organization control, including ownership-sensitive operations.
- admin: invite members, manage non-owner roles and inspect audit history.
- member: ordinary organization membership.
- viewer: read-only organization membership metadata.

Role checks deny by default. An admin cannot change or remove an owner. The underlying registry prevents removal or demotion of the last owner.

## Invitations
An owner or admin can issue an invitation for an email address. The token is returned only to the trusted API caller, stored as a SHA-256 digest, expires within the configured lifetime, is bound to the normalized email of the accepting authenticated account and can be consumed once. No email provider is configured; operators must deliver tokens through a separately reviewed channel. Treat invitation tokens as secrets.

## API
- POST /organizations
- GET /organizations
- GET /organizations/{organization_id}/members
- POST /organizations/{organization_id}/invitations
- POST /organizations/invitations/accept
- PATCH /organizations/{organization_id}/members/{target_user_id}
- DELETE /organizations/{organization_id}/members/{target_user_id}
- GET /organizations/{organization_id}/audit

Every endpoint requires an authenticated account bearer session and checks organization roles where applicable. Organization routes bypass the separate operator-token middleware only because each route independently enforces the account session and organization role.

## Explicit limitations
This milestone does not yet isolate task, AI, PICO, Intelligence or file records by organization. It does not configure outbound email, MFA, external identity providers, distributed rate limiting or a production tenant migration system. The invitation token response must not be exposed in public logs.
