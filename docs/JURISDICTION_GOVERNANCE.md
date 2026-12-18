# Jurisdiction Rule Approval Workflow

## Purpose
The governance ledger adds a two-person review workflow for proposed jurisdiction rule records. It is separate from the rule registry and has no public API route in this milestone.

## Workflow
A proposer submits a schema-validated immutable rule proposal. The proposal is identified by a SHA-256 digest of its canonical JSON representation. The proposer cannot approve their own proposal. Two distinct approvers are required for an approved status. A rejection closes the proposal. Each approver can act only once per proposal. Proposal and review-decision mutations also write a durable audit-outbox event in the same SQLite transaction as the governance change. This prevents a committed proposal/review from silently losing its audit work item.

Approval status is a workflow record, not proof of legal correctness and not automatic activation in the operational rule registry. A separate controlled activation step must verify the approved proposal hash, source evidence, reviewer authority and current review dates before inserting an active rule. The current milestone deliberately does not automate that final activation step.

## Security boundary
The module is a persistence primitive, not a complete identity or authorization system. Callers must supply authenticated stable identities from a trusted identity layer. The outbox exposes `pending_audit_events()` and `dispatch_audit_events(recorder)`. Dispatch to the shared kernel journal is an explicit integration step; it is not automatically scheduled or wired into the HTTP API in this milestone. Delivery is at-least-once, so downstream consumers should deduplicate by `audit_event_id`. A recorder failure leaves the event pending. Before production use, wire a trusted dispatcher to `Kernel.record_event`, enforce authenticated stable identities and role-based reviewer eligibility, separation of duties across organizations, append-only off-host audit retention, alerting, and administrator recovery procedures. SQLite permissions and database backups remain part of the trust boundary.

## Free Core
This workflow is not connected to entitlements and cannot disable or limit the permanently free local-first core.

## Validation
Tests cover durable outbox creation, retry after recorder failure, and event dispatch metadata. Tests are authored but not executed here. GitHub Actions remain untriggered. Approval count does not equal jurisdiction coverage or legal compliance certification.
