# Stage 2 — WORLD EARNING ENGINE

Status: expanded implementation foundation committed to `feature/world-plugin-hub-x-stage-2`.
Pull request: https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/pull/8

## Delivered API surfaces

All endpoints are mounted under `/hub/earning`. Authenticated endpoints use the existing WORLDCORE bearer account session.

### Earning engine and opportunity intake
- `GET /health`
- `POST /opportunities`
- `GET /opportunities?country_code=CZ&category=web-development`
- `GET /radar/matches`
- `GET /dashboard`
- `GET /fee-quote?amount=100&currency=EUR`
- `GET /revenue/policy`

Radar matches are a transparent keyword baseline against self-submitted skill names and user-submitted opportunities. It is not autonomous global market intelligence, external demand discovery, an employment decision, or a verified skill assessment.

### WORLD LEARN
- `GET /learning/courses`
- `POST /learning/enroll/{course_id}`
- `POST /learning/lessons/complete`
- `GET /learning/me`

Includes three starter learning paths, enrollment, idempotent lesson completion and progress. Completion records are not accredited certificates or proof of professional competence.

### WORLD TRUST
- `POST /skills/evidence`
- `GET /skills/me`
- `POST /trust/reviews`
- `GET /trust/me`

Evidence remains unverified. A review request is queued as `pending_review`; no reviewer console, identity verification, accreditation or automated fraud decision is implemented. Evidence ownership is checked before a review request is accepted.

### WORLD WORK and MICROBUSINESS
- Existing Stage 1 marketplace routes remain the source of truth for service listings, buyer demand, matching, provider interest, quotes and internal orders.
- `POST /microbusinesses`
- `GET /microbusinesses/me`
- `POST /microbusinesses/{business_id}/request-publication`

Microbusiness publication requests enter `pending_review`; this does not create a public storefront or register a legal business. Existing marketplace data is not duplicated.

### WORLD PLUGIN
- `POST /plugins/submissions`
- `GET /plugins/submissions/me`
- `POST /plugins/submissions/{submission_id}/request-review`

Seller submissions support version, category and pricing metadata. Publication and installation remain disabled pending package scanning, permission review, compatibility checks, licensing and billing.

### WORLD GROWTH
- `GET /growth/me`

Provides account-scoped progress counts and deterministic milestones. It does not claim verified outcomes, customer acquisition or income.

## Frontend workspace

The existing React application now includes `frontend/src/EarningPanel.tsx`:
- Sign-in using an existing WORLDCORE account; the bearer token is held in component memory only.
- Learning catalogue and enrollment.
- Skill evidence submission.
- Opportunity match display with heuristic disclaimer.
- Microbusiness draft creation and progress milestones.
- Explicit sign-out; no token is persisted to local storage.

The panel is integrated into the existing application shell. Frontend build and browser verification have not been run.

## Persistence and security boundaries
- Uses SQLite tables with indexes and uniqueness constraints; repeated lesson completion and review requests are idempotent.
- All personal learning, evidence, business and plugin records are scoped to the authenticated user.
- Trust review requests validate that the evidence belongs to the requesting user.
- Platform fee rate is read from server configuration `WORLDCORE_PLATFORM_FEE_BPS` (default 500 basis points, permitted range 0–2000); callers cannot override it.
- Fee calculations use decimal rounding. Quotes are estimates only.
- Organization-level tenancy, reviewer authorization, moderation, retention/export/deletion workflows and production migrations remain release blockers.

## Explicitly not implemented
- No payment provider, card charging, escrow, custody, payout, refunds, chargebacks or real financial ledger.
- No actual plugin publishing, execution or paid licensing.
- No public microbusiness storefront or company registration.
- No identity verification or accredited certification.
- No autonomous external opportunity feeds; connectors require source licensing, consent and quality controls.
- No guarantee of work, customers or income.

## Validation status
- API and integration test files are committed but **have not been executed**.
- GitHub Actions/workflows have **not** been run.
- No deployment, production migration or public launch has been performed.
- Manual code review, lint, test suite, frontend build, tenant-isolation review, dependency/security review and jurisdiction review remain mandatory before merge.
