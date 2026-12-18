# Jurisdiction Rule Approval Workflow

## Purpose
The governance ledger adds a two-person review workflow for proposed jurisdiction rule records. It is separate from the operational rule registry and is exposed through authenticated API routes.

## Workflow
A proposer submits a schema-validated immutable rule proposal. The proposal is identified by a SHA-256 digest of its canonical JSON representation. The proposer cannot approve their own proposal. Two distinct approvers are required for an approved status. A rejection closes the proposal. Each approver can act only once per proposal. Proposal and review-decision mutations also write a durable audit-outbox event in the same SQLite transaction as the governance change. This prevents a committed proposal/review from silently losing its audit work item.

Approval status is a workflow record, not proof of legal correctness and not automatic activation in the operational rule registry. A separate controlled activation step must verify the approved proposal hash, source evidence, reviewer authority and current review dates before inserting an active rule. The current milestone deliberately does not automate that final activation step.

## Security boundary
The governance ledger is now exposed through authenticated API routes. Global roles are stored separately from organization memberships in `jurisdiction_global_roles`: `global_admin`, `reviewer`, and `auditor`. The access-control service validates each assigned identity against an active account in the authentication store. Organization admin/member roles never imply global jurisdiction permissions. The outbox exposes `pending_audit_events()` and `dispatch_audit_events(recorder)`. Dispatch to the shared kernel journal is an explicit integration step; it is not automatically scheduled or wired into the HTTP API in this milestone. Delivery is at-least-once, so downstream consumers should deduplicate by `audit_event_id`. A recorder failure leaves the event pending. Role grants and revocations are recorded in a transactional outbox and dispatched idempotently to `Kernel.record_event`; an interrupted dispatch leaves the event pending for retry. Deployment bootstrap identities are supplied with `WORLDCORE_JURISDICTION_ADMINS` and `WORLDCORE_JURISDICTION_REVIEWERS` as comma-separated account user IDs. The referenced accounts must already exist and be active when the application starts. Global administrators can then manage roles through `/jurisdiction/governance/roles`. Keep bootstrap variables in protected deployment configuration. Production still requires MFA for privileged accounts, separation of duties, append-only off-host audit retention, alerting, access review, and recovery procedures. SQLite permissions and database backups remain part of the trust boundary.

## Free Core
This workflow is not connected to entitlements and cannot disable or limit the permanently free local-first core.

## Validation
Tests cover durable outbox creation, retry after recorder failure, and event dispatch metadata. Tests are authored but not executed here. GitHub Actions remain untriggered. Approval count does not equal jurisdiction coverage or legal compliance certification.


## Authenticated API and kernel audit integration

The HTTP API exposes authenticated proposal submission, proposal lookup, review decisions, review scheduling, global role management, and audit-outbox dispatch under `/jurisdiction/governance`. Proposal submitters are derived from the validated account session; caller-supplied actor identities are not accepted. Global review decisions require a persisted `reviewer` or `global_admin` role. Global role management requires `global_admin`. An empty role registry fails closed with HTTP 403. Environment variables are used only for initial, idempotent bootstrap; subsequent changes are persisted in SQLite and audited.

Governance outbox delivery now uses the existing kernel hash-chain journal. Kernel audit entries retain the authenticated actor ID, and the outbox event ID is reused as the kernel event ID so interrupted dispatches are idempotent. A repeated event ID with different content is rejected. The kernel's default events continue to use the system actor. The API attempts dispatch after each proposal/review mutation and exposes a reviewer-only retry endpoint if the kernel journal is temporarily unavailable.

Approved proposals are not automatically activated as jurisdiction rules. Activation remains a separate controlled operation. The API does not provide legal certification or make an allow/deny decision by itself.


## Global role API

- `GET /jurisdiction/governance/roles` — list global roles; global administrator only.
- `POST /jurisdiction/governance/roles` — assign or change a role; global administrator only. The target must be an existing active account.
- `DELETE /jurisdiction/governance/roles/{user_id}` — revoke a role; global administrator only.
- `GET /jurisdiction/governance/review-schedule` — reviewer or global administrator.
- `POST /jurisdiction/governance/audit/dispatch` — reviewer or global administrator; retries both governance and role audit outboxes.

The role store prevents removing or demoting the last global administrator. Role changes are recorded in a SQLite audit ledger and a transactional outbox before they are dispatched to the kernel hash-chain journal. Global roles are not organization-scoped and must not be inferred from tenant membership.

## Remaining security work

MFA is not yet enforced for global administrators or reviewers. There is not yet a full customer-organization rule namespace or organization-scoped activation workflow. Approved proposals remain separate from active operational rules. Off-host immutable audit retention, key management, backup/restore drills, and production penetration testing remain outstanding.
