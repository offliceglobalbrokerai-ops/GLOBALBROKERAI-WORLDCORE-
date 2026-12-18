# WORLD EARNING ENGINE — Stage 2 external validation plan

Status: prepared; **nothing in this plan has been executed**.

This plan is intended for the separate validation environment. It does not imply that the current branch has passed any check.

## 1. Current automated test inventory

The branch contains 33 authored tests across:

| File | Test cases | Coverage |
|---|---:|---|
| `tests/test_world_earning_engine.py` | 8 | Authentication, moderated opportunities, owner-scoped withdrawal, dashboard, currency-aware fee estimates and account data export isolation |
| `tests/test_world_earning_extended.py` | 18 | Learning, assessment scoring, practical project review, trust ownership, opportunity moderation/reports, plugin manifests and organization ZIP upload, business directory/inquiries, revenue policy |
| `tests/test_world_workflows.py` | 2 | Marketplace order lifecycle, participant messages, dispute review and separation of duties |
| `tests/test_world_payment_sandbox.py` | 4 | HMAC webhook signatures, event idempotency, integer minor units, zero-decimal currency ledger |
| **Total** | **32** | Authored only; not executed |

## 2. Required automated checks

Run in the separate environment, record the exact command, tool version, exit code and log artifact:

1. Python dependency installation from the repository's declared lock/requirements source.
2. Targeted earning tests, then the complete backend test suite.
3. Static lint and Python type checks using the repository's configured tools.
4. Frontend dependency installation, TypeScript check, lint and production build.
5. API schema/OpenAPI generation and route registration check.
6. Database initialization against both a fresh database and a copy of the supported prior schema.
7. Migration/rollback verification before any production database is considered.

Do not infer successful validation from the existence of test files.

## 3. Functional acceptance

- Account authentication, invalid/expired session rejection, account-to-account data isolation, authenticated personal data export across earning/learning/trust/plugins/marketplace records, export exclusion of unrelated accounts, and notification ownership/read-state controls and marketplace participant event notifications.
- Opportunity submissions always use `user_demand` provenance and start in `pending_review`.
- Opportunity reports enforce ownership/duplicate controls, reviewer separation of duties, uphold/dismiss transitions, listing suspension and notifications.
- Authors cannot approve their own opportunities; unauthorized reviewers are denied.
- Only approved opportunities appear in public listings and radar results.
- Owners can list and withdraw only their own eligible opportunities.
- Radar country, language, category and budget filters behave correctly; budget bounds require a currency and never compare different currencies.
- Matching explanations expose the keyword heuristic and do not claim hiring decisions or verified competence.
- Course enrollment, practical lesson content/exercises/deliverables, required learner reflections, idempotent lesson completion, assessment answer privacy, scoring, account-scoped attempt history, project submission after lesson completion, independent reviewer approval and verified evidence creation.
- Skill evidence ownership, review request lifecycle, reviewer audit and self-review denial.
- Microbusiness ownership, draft editing, draft lock after publication-review submission, public-directory approval gating, owner-ID privacy, inquiry sender/owner isolation, owner replies and sender reply history, and explicit absence of full storefront/legal registration.
- Plugin seller ownership, semantic version validation, package-manifest identifiers, capability/dependency validation, safe entrypoint paths, reviewer-visible permissions, organization admin checks, tenant declaration registration, ZIP upload/SHA-256/archive validation and disabled execution/publication.
- Marketplace buyer/provider role transitions, participant-only messaging, dispute access and independent dispute resolution.
- WORLD GROWTH counts and milestones reconcile to account-scoped earning, inquiry and marketplace records without claiming income or independently verified commercial outcomes.
- Fee estimates use server-controlled basis points and the correct currency exponent.
- Sandbox webhook signature verification, event ID idempotency, payload-reuse rejection, capture/refund accounting, account ledger isolation and per-currency provider/buyer summary reconciliation.
- UI sign-in/sign-out, refresh, loading/error states, responsive layouts, keyboard operation and no persistent bearer-token storage.

## 4. Security and privacy review

- Review authentication, authorization, reviewer allowlists and separation of duties.
- Test cross-account IDOR attempts for every read, update, withdraw, review and ledger route.
- Verify rate limits, input limits, SQL parameterization, error-message disclosure and audit-log integrity.
- Inspect dependency vulnerabilities, secret handling, CORS, CSRF assumptions and transport security in the intended deployment.
- Verify personal data export completeness and field minimization; define retention, deletion, consent, data residency and incident response. The current export endpoint does not delete records or include external-provider-held data.
- Complete an organization/tenant isolation design and tests before enabling organization-wide earning data. Current earning records are account-scoped, not a fully implemented organization-tenant model.

## 5. External integrations and approvals — not ordinary test-only work

These require real decisions, credentials, contracts or independent sign-off; tests alone cannot complete them:

- Payment provider selection, merchant onboarding, production credentials, webhook registration, reconciliation and payout/chargeback model.
- Country-by-country legal, tax, consumer, employment/contractor, privacy and marketplace review.
- Licensed external opportunity data sources, permitted use, provenance and freshness agreements.
- Identity/KYC and independent skill-verification providers, appeals and reviewer operating procedures.
- Plugin package upload, malware/dependency scanning, permission review, compatibility review and publication operations.
- Organization-level tenancy, data-retention controls, production database migrations, monitoring, backups and incident response.

Do not enable real money movement, public plugin execution or regulated country launches until the corresponding provider and legal gates are complete.

## 6. Release decision

Stage 2 may be considered technically validated only when all required automated checks and manual acceptance cases pass, findings are fixed, security/privacy review is signed off, and deployment configuration is reviewed. Production launch remains a separate decision requiring the external gates above.

No tests, Actions, deployment or production migration have been run as part of preparing this plan.
