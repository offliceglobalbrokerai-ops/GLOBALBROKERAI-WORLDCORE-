# Organization-scoped jurisdiction governance

## Scope and isolation

Customer organization rules use a separate SQLite proposal and approval namespace from global jurisdiction governance. Every repository read and write requires both `organization_id` and `proposal_id`; a proposal identifier alone cannot retrieve or mutate another tenant's record. The API derives the actor from the authenticated account session and checks membership using the existing organization access service.

Only organization owners and admins may submit or review organization proposals. Viewers and members cannot submit or approve. Two distinct organization admins are required to approve; the proposer cannot approve their own proposal. A rejection closes the proposal. Organization membership never grants a global jurisdiction role, and global jurisdiction roles are not consulted by organization-scoped endpoints.

## API

- `POST /organizations/{organization_id}/jurisdiction/governance/proposals` — owner/admin proposes a validated rule.
- `GET /organizations/{organization_id}/jurisdiction/governance/proposals/{proposal_id}` — organization member reads a proposal within that organization.
- `POST /organizations/{organization_id}/jurisdiction/governance/proposals/{proposal_id}/decision` — owner/admin records an approval or rejection.

## Safety boundaries

The proposal workflow is not legal advice, legal certification, or automatic rule activation. Approved proposals remain proposals; they are not inserted into the global operational jurisdiction registry. Tenant-scoped activation, organization-level immutable audit dispatch, MFA enforcement, production key management, and off-host audit retention remain separate work.

## Free Core and validation

This module uses the existing local SQLite stack and does not change entitlements or payment behavior. Tests are authored but not executed in this change. GitHub Actions are not required and were not triggered.
