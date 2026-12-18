# WORLD CORE X — External Acceptance Package

Date: 2026-12-18
Status: test plan only; no tests or builds were executed while preparing this package.
Target branch: `worldcore-development`

## 1. Purpose

This package defines the evidence required before declaring the consolidated platform ready for external testing, pilot or production. It is a checklist and execution plan, not evidence that any test has passed.

## 2. Test execution boundary

The current development work intentionally does not run:
- Python unit/API/integration tests.
- Frontend build or browser tests.
- Security, dependency or secret scans.
- Performance/load tests.
- GitHub Actions.

Run these in the separately designated test environment after code freeze and environment preparation. Record exact commands, commit SHA, environment, date, operator, result, logs and exclusions.

## 3. Required test layers

### A. Repository and source integrity
- [ ] Confirm tested commit SHA and target branch.
- [ ] Review complete diff and changed-file list.
- [ ] Confirm no changes to `main`.
- [ ] Confirm no credentials, tokens, private keys, production databases or customer exports are included.
- [ ] Review dependency lockfiles and software bill of materials.
- [ ] Confirm migrations are additive or have an approved recovery plan.
- [ ] Confirm no unexpected network calls or paid provider fallback.

### B. Installation and compatibility
- [ ] Fresh local install on supported Python version.
- [ ] Fresh frontend dependency install.
- [ ] Fresh SQLite database initialization.
- [ ] Upgrade from every supported prior schema version.
- [ ] Interrupted migration and recovery.
- [ ] Optional PostgreSQL adapter validation when implemented.
- [ ] Termux/Android validation where included in release scope.
- [ ] Offline/local-first Free Core operation.

### C. Identity and account security
- [ ] Registration, login, logout and session revocation.
- [ ] Password hashing and password reset lifecycle.
- [ ] MFA enrollment, challenge, recovery and disable flow once implemented.
- [ ] Expired, revoked and replayed token rejection.
- [ ] Rate limiting and brute-force controls.
- [ ] Privileged operation re-authentication.
- [ ] Service credential scope and revocation.

### D. Authorization and tenant isolation
- [ ] Personal user can access only owned records.
- [ ] Organization member can access only authorized organization records.
- [ ] Viewer/editor/admin role boundaries.
- [ ] Last-owner invariant.
- [ ] Cross-tenant reads denied.
- [ ] Cross-tenant writes denied.
- [ ] Cross-tenant exports, files, graph edges, events and search denied.
- [ ] Background jobs re-check tenant and actor authorization.
- [ ] Legacy unassigned records are not exposed as organization data.
- [ ] Support access is scoped, time-limited and audited.

### E. Kernel and plugin execution safety
- [ ] Kernel lifecycle dependency invariants.
- [ ] Concurrent enable/disable and duplicate execution handling.
- [ ] Capability grants deny by default.
- [ ] Invalid/non-finite JSON payload rejection.
- [ ] Resource reservations released on all exit paths.
- [ ] Worker restart does not silently replay unsafe work.
- [ ] Plugin manifests and archives treated as hostile input.
- [ ] Archive traversal, symlink, zip-bomb and oversized file cases.
- [ ] No plugin code executes inside the API process.
- [ ] External OS sandbox enforces filesystem, network, syscall and resource boundaries.
- [ ] Sandbox unavailable/compromised state fails closed.
- [ ] Timeout, cancellation, kill and audit behavior verified.

### F. AI Workforce and tool safety
- [ ] Explicit provider/model selection.
- [ ] No silent paid provider fallback.
- [ ] Provider timeout and malformed output handling.
- [ ] Prompt injection from documents, search and tool output is isolated.
- [ ] Approval is scoped, recorded and rechecked at execution.
- [ ] Unauthorized external actions denied.
- [ ] Cancellation and stale-run recovery.
- [ ] Quotas, concurrent run limits and cost budgets.
- [ ] Output provenance and evidence references.
- [ ] No secrets in prompts, logs or outputs.

### G. Commerce and payments (only when implemented)
- [ ] Planned catalogue entries cannot be purchased.
- [ ] Free Core works without billing or remote entitlement.
- [ ] Provider webhook signature verification.
- [ ] Replay and duplicate event rejection.
- [ ] Idempotent order/payment/refund operations.
- [ ] Payment/refund/dispute/payout reconciliation.
- [ ] Entitlement granted only after verified backend state.
- [ ] Cancellation and payment failure do not disable Free Core.
- [ ] No raw card data or CVV stored.
- [ ] Currency rounding and ledger balance verified.

### H. Jurisdiction and localization
- [ ] Unknown country/rule fails closed for regulated/commercial capabilities.
- [ ] Expired and overdue rule review rejected or routed to manual review.
- [ ] Rule version/evidence/reviewer history retained.
- [ ] Country selection is not treated as proof of residence or legal eligibility.
- [ ] Locale, currency, date, time and number formatting.
- [ ] Data residency and transfer policy verified for each launch region.
- [ ] Qualified local legal review evidence attached.
- [ ] Free Core remains available with empty jurisdiction registry.

### I. Documents, assets and privacy
- [ ] File type, size and content validation.
- [ ] Access permissions and sharing revocation.
- [ ] Version history and integrity hash.
- [ ] Retention, export and deletion workflow.
- [ ] Legal hold behavior.
- [ ] Contract/signature evidence.
- [ ] IP/license ownership and expiry.
- [ ] Restricted health data isolation and consent, if enabled.

### J. Frontend and accessibility
- [ ] Production build.
- [ ] Browser smoke tests for supported browsers.
- [ ] Responsive mobile/tablet/desktop behavior.
- [ ] Keyboard-only navigation.
- [ ] Screen reader labels and focus order.
- [ ] Contrast and zoom.
- [ ] Reduced motion.
- [ ] Error, empty, loading and offline states.
- [ ] UI never displays planned capability as active.

### K. Operations and resilience
- [ ] Health/readiness endpoints.
- [ ] Structured logs and correlation IDs.
- [ ] Audit integrity verification.
- [ ] Backup and restore drill.
- [ ] Database corruption/recovery scenario.
- [ ] Queue backpressure and worker restart.
- [ ] Rate limiting and abuse alerts.
- [ ] Incident response tabletop.
- [ ] SLO and capacity measurements.
- [ ] Regional outage and failover test when regional deployment exists.

## 4. Acceptance severity

- BLOCKER: unauthorized access, cross-tenant data leak, unsafe code execution, payment corruption, Free Core lockout, secret exposure or data loss.
- CRITICAL: security bypass, unreviewed regulated capability, failed restore, incorrect entitlement or missing audit for consequential operation.
- HIGH: major workflow failure, inaccessible core workflow, unreliable recovery or significant data integrity issue.
- MEDIUM: degraded non-critical behavior with safe workaround.
- LOW: cosmetic or documentation issue without material security/data impact.

No BLOCKER or CRITICAL issue may remain open for a production release. HIGH issues require explicit risk acceptance by the accountable owner and must not undermine legal/security obligations.

## 5. Evidence record template

For every test or review, record:

| Field | Value |
|---|---|
| Evidence ID | |
| Requirement / test case | |
| Commit SHA | |
| Branch | |
| Environment and versions | |
| Exact command or procedure | |
| Date and operator | |
| Result: PASS / FAIL / BLOCKED / NOT RUN | |
| Logs/report reference | |
| Defect IDs | |
| Exclusions and limitations | |
| Reviewer and approval | |

Never use PASS for a test that was only written, inspected or planned.

## 6. Release decision checklist

- [ ] All in-scope acceptance cases executed.
- [ ] All BLOCKER and CRITICAL defects closed.
- [ ] Tenant isolation and authorization evidence reviewed.
- [ ] Security and privacy review complete.
- [ ] Jurisdictional legal review complete for launch regions.
- [ ] Backup/restore and incident procedures demonstrated.
- [ ] Support ownership and customer communication ready.
- [ ] Feature catalogue accurately reflects implementation readiness.
- [ ] Free Core invariants verified.
- [ ] Release owner signs the decision.

## 7. Current status

All items in this document are NOT RUN unless a separately recorded evidence record says otherwise. This file is an acceptance plan only. No build, test, security scan, load test, deployment or GitHub Actions run is claimed.
