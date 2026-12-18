# WORLD PLUGIN HUB X — Stage 2 progress

Updated: 2026-12-18
Branch: `feature/world-plugin-hub-x-stage-2`
Pull request: https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/pull/8

## Overall implementation estimate: 79%

This is an estimate of delivered engineering scope, not a test pass rate, security certification or production-readiness claim. Automated tests and GitHub Actions have deliberately not been run.

| Workstream | Completion | Delivered | Remaining |
|---|---:|---|---|
| 2.1 Earning Engine foundation | 84% | Authenticated API, SQLite storage, owner-scoped opportunity lifecycle, personal dashboard, server-controlled fee policy and currency-aware decimal fee quote | Organization tenancy, generalized event audit, migrations, production operations |
| 2.2 Opportunity Radar | 72% | Moderated opportunity intake, owner status/withdrawal, country/language/category/currency-qualified budget filters, transparent evidence-weighted matching, authenticated abuse reports and independent reviewer suspension workflow | Licensed external demand feeds, advanced ranking, availability matching, reporting and anti-abuse operations |
| 2.3 WORLD LEARN | 90% | Three practical paths with lesson content, exercises and deliverables, required reflections, interactive assessments/history, lesson project submissions and independent project review | Course authoring/admin, practical project review, accessible content, accredited partners |
| 2.4 WORLD TRUST | 80% | User-owned skill evidence, review requests, independent learning-project review that can create verified project evidence, allowlisted decisions, audit records and self-review protection | Full case-management console, independent verification, identity provider, appeals, fraud controls |
| 2.5 WORLD WORK | 83% | Existing marketplace plus role-checked order transitions, participant messaging, reviewer dispute queue, audited dispute resolution and self-resolution protection | Payment settlement, notifications, service-level tooling and production case management |
| 2.6 WORLD MICROBUSINESS | 78% | Owner-scoped draft creation/editing, publication review, privacy-limited public directory, authenticated customer inquiries, owner reply inbox and sender reply history | Full storefront/checkout, CRM pipeline, invoicing, tax/local legal integrations, customer acquisition |
| 2.7 WORLD PLUGIN | 65% | Seller submission metadata, version uniqueness, pricing model, review queue, reviewer decisions and frontend seller/reviewer actions | Package upload/scanning, permission review, sandbox compatibility, publishing, licensing and billing |
| 2.8 WORLD GROWTH | 52% | Account-scoped counts and milestones for reviewed skills, approved opportunities/businesses/plugins, learning, completed provider orders and two-way business inquiries | Verified outcome data, income attribution, retention analytics, privacy controls, cohort and conversion reporting |
| 2.9 WORLD REVENUE | 68% | Server-controlled fee policy, currency-exponent-aware estimates, signed sandbox webhook, idempotent capture/full-refund ledger, per-currency provider net/fee and buyer-spend summaries | Real provider SDK/checkout, production keys, reconciliation, chargebacks, payout rails and finance controls |
| 2.10 Integration and release readiness | 90% | Routers mounted, React workspace with practical lesson reader/reflections, opportunity lifecycle, editable business drafts, public directory/inquiries, growth metrics and reviewer UI, marketplace lifecycle, signed sandbox ledger and revenue summaries, in-app notifications and 31 deferred tests authored | Execute tests/lint/build, frontend browser verification, tenant isolation, security review, legal review and manual release gates |

The overall estimate is the simple average of the ten workstream estimates above (rounded to the nearest whole percent).

## New committed scope in this continuation
- Opportunity Radar now holds all user-created demand in `pending_review` until an independent allowlisted reviewer approves it. Authors cannot approve their own opportunities; approved demand alone enters the public radar.
- Added owner-scoped opportunity status, withdrawal, independent moderation queue and audited decisions; the frontend now supports opportunity submission, moderation and withdrawal.
- Added owner-only microbusiness draft editing, locked after submission for publication review, plus a privacy-limited public directory for approved records that omits owner account IDs. Authenticated customers can send inquiries, owners can reply from an account-scoped inbox, and senders can view replies; the React workspace supports both sides.
- Added practical learning project submissions gated on completed lessons, an independent reviewer queue, self-review protection and reviewer-approved project evidence added to the learner's skill profile.
- Added account-scoped in-app notifications with unread counts and read state, triggered by business inquiries/replies, marketplace order/message/dispute events and opportunity, learning-project, skill, business and plugin review outcomes.
- Plugin submissions now generate a validated package manifest using the existing WORLDCORE manifest parser, including semantic version, requested capabilities, dependencies and safe relative entrypoint checks; reviewers see the declared permission set. When a seller links an organization they administer, approval registers the declaration in the existing tenant plugin store. The seller UI then uploads ZIP bytes through the existing organization package API with SHA-256 verification and safe manifest/archive validation. Malware scanning, runtime sandboxing and publication remain.
- Added account revenue summaries grouped by currency, separating provider net/fees from buyer spend and applying signed refund entries; the UI labels all figures sandbox-only and performs no currency conversion.
- Expanded WORLD GROWTH with account-scoped counts and deterministic milestones for verified skills, approved opportunities/businesses/plugins and completed marketplace provider orders. Income attribution remains explicitly unavailable.
- Radar matching now supports country, language, category and budget filters, with transparent text overlap and additional weighting for independently reviewed evidence.
- Fee estimates now use zero-, two- and three-decimal currency minor units, aligned with the sandbox ledger.
- `world_plugin_hub_x/api/earning_extended.py`: WORLD LEARN, trust-review request workflow, keyword opportunity matching, plugin seller submissions, microbusiness publication request, revenue policy and growth milestones.
- `worldcore/app.py`: initializes and mounts the extended service router.
- `world_plugin_hub_x/api/earning.py`: fee policy is server-controlled via `WORLDCORE_PLATFORM_FEE_BPS`; decimal rounding is used and caller-supplied fee rates are no longer accepted.
- `tests/test_world_earning_extended.py`: deferred integration tests for course completion gates, learning assessments, trust ownership, opportunity moderation and ownership, radar filters, plugin review, business publication, revenue disclosure and currency-aware fee configuration.
- `world_plugin_hub_x/STAGE_2.md`: endpoint inventory, behavior and explicit non-production boundaries.
- `world_plugin_hub_x/STAGE_2_TEST_PLAN.md`: separate-environment validation matrix, 26-test inventory, security/privacy checks and external release gates.
- `frontend/src/EarningPanel.tsx`: account sign-in, practical lesson reader/exercises/reflections, interactive knowledge checks and assessment history, lesson completion, skill review requests, opportunity submission/status/withdrawal and radar filters, editable microbusiness drafts, public business inquiries, owner replies and customer reply history, in-app notifications, inquiry growth milestones, plugin submissions, sandbox ledger readout and allowlisted reviewer queue UI; token held in memory only.
- `frontend/src/App.tsx` and `frontend/src/styles.css`: integrated responsive workspace.
- `WORLDCORE_EARNING_REVIEWER_IDS`: server-side allowlist for earning submission decisions; decisions are persisted in an audit table.
- `WORLDCORE_MARKETPLACE_REVIEWER_IDS`: server-side allowlist for marketplace dispute resolution; decisions are persisted on dispute records.
- `WORLDCORE_SANDBOX_WEBHOOK_SECRET`: optional sandbox-only HMAC secret for idempotent payment-event ingestion; no charge is initiated. Ledger amounts use ISO-style zero-, two- and three-decimal currency exponents.
- Marketplace order workflow now includes provider/buyer transitions, participant messages, participant-scoped disputes, and reviewer-only queue/decision routes.

## Deferred validation
- Tests are written but **NOT RUN**, at the user's request.
- Lint/type checks are **NOT RUN**.
- GitHub Actions/workflows are **NOT RUN**.
- No merge, deployment, production migration or public launch.
- Test execution and any fixes based on actual test results are intentionally deferred to the separate test environment.

## Remaining release blockers
1. Organization/tenant-level authorization across every earning and marketplace record.
2. Reviewer console, identity verification, appeals and operational separation of duties (API reviewer allowlist and audit trail are only the first layer).
3. Full course management, assessment and practical skill evaluation.
4. Production-grade opportunity sources, matching and moderation.
5. Payment settlement, notifications, service-level tooling and production dispute case management.
6. Plugin package storage, scanning, sandbox review, publication, licensing and billing.
7. Real provider SDK/checkout, production keys, reconciliation, chargebacks, payout rails and finance controls. Sandbox webhook and ledger primitives are implemented.
8. Frontend integration, accessibility and localization.
9. Data retention/export/deletion, privacy threat model, security review and country-specific legal review.
10. Run tests, lint, frontend build and manual acceptance in the separate validation environment.

## Non-claims
The platform does not guarantee income, work, customers or investment returns. Skill evidence is not verified; course completion is not accreditation; review requests are not approvals. Fee quotes do not collect or transfer money. No real financial ledger or payout exists.
