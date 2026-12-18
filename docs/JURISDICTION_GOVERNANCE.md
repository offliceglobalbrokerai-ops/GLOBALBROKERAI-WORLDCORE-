# Jurisdiction Rule Approval Workflow

## Purpose
The governance ledger adds a two-person review workflow for proposed jurisdiction rule records. It is separate from the rule registry and has no public API route in this milestone.

## Workflow
A proposer submits a schema-validated immutable rule proposal. The proposal is identified by a SHA-256 digest of its canonical JSON representation. The proposer cannot approve their own proposal. Two distinct approvers are required for an approved status. A rejection closes the proposal. Each approver can act only once per proposal.

Approval status is a workflow record, not proof of legal correctness and not automatic activation in the operational rule registry. A separate controlled activation step must verify the approved proposal hash, source evidence, reviewer authority and current review dates before inserting an active rule. The current milestone deliberately does not automate that final activation step.

## Security boundary
The module is a persistence primitive, not a complete identity or authorization system. Callers must supply authenticated stable identities from a trusted identity layer. Before production use, enforce role-based reviewer eligibility, separation of duties across organizations, append-only off-host audit retention, alerting, and administrator recovery procedures. SQLite permissions and database backups remain part of the trust boundary.

## Free Core
This workflow is not connected to entitlements and cannot disable or limit the permanently free local-first core.

## Validation
Tests are authored but not executed here. GitHub Actions remain untriggered. Approval count does not equal jurisdiction coverage or legal compliance certification.
