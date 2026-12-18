# Stage 2 — WORLD EARNING ENGINE

Status: expanded implementation foundation committed to `feature/world-plugin-hub-x-stage-2`.
Pull request: https://github.com/offliceglobalbrokerai-ops/GLOBALBROKERAI-WORLDCORE-/pull/8

## Delivered API surfaces

Earning endpoints are mounted under `/hub/earning`; marketplace and payment endpoints are mounted under `/hub`. Authenticated endpoints use the existing WORLDCORE bearer account session. The sandbox payment webhook uses HMAC signature authentication instead of an account session.

### Earning engine and opportunity intake
- `GET /data-export` (authenticated account export across earning, learning, trust, plugin, marketplace and sandbox-ledger records; does not delete data or include external-provider-held records)
- `GET /notifications/me?unread_only=true`
- `POST /notifications/{notification_id}/read`
- `GET /health`
- `POST /opportunities` (new submissions enter `pending_review`)
- `GET /opportunities?country_code=CZ&category=web-development` (approved/open opportunities only)
- `GET /opportunities/me` (owner-scoped moderation status)
- `POST /opportunities/{opportunity_id}/withdraw` (owner-only withdrawal)
- `POST /opportunities/{opportunity_id}/reports` (authenticated abuse report)
- `GET /radar/matches?country_code=CZ&language=cs&category=web-development&min_budget=100&max_budget=1000&currency=EUR`
- `POST /review/opportunities/{opportunity_id}/decision` (allowlisted reviewer; audited)
- `POST /review/opportunity-reports/{report_id}/decision` (independent uphold/dismiss; upheld reports suspend open listings)
- `GET /dashboard`
- `GET /fee-quote?amount=100&currency=EUR`
- `GET /revenue/policy`
- `POST /hub/payments/webhooks/sandbox`
- `GET /hub/my/revenue-ledger`

New user-submitted opportunities remain private in `pending_review` until an independent reviewer approves them. Authors cannot approve their own submissions. Owners can inspect status and withdraw pending or open opportunities. Other authenticated users can report an open listing; duplicate reports and self-reports are blocked. Independent reviewers can uphold or dismiss reports, and upheld reports suspend an open listing. Radar filters support country, language, category and budget; min/max budget filters require an explicit currency so amounts in different currencies are never compared. Matching uses text overlap from submitted skill names/descriptions, with additional weight for evidence marked verified by a reviewer. It remains a transparent discovery heuristic, not autonomous global market intelligence, a hiring decision, or a guarantee of work.

### WORLD LEARN
- `GET /learning/courses`
- `POST /learning/enroll/{course_id}`
- `POST /learning/lessons/complete`
- `GET /learning/me`
- `GET /learning/assessment-attempts/me` (account-scoped result history)
- `POST /learning/projects` (submit practical work for a completed lesson)
- `GET /learning/projects/me` (learner's own project submissions)
- `GET /learning/assessments/{course_id}`
- `POST /learning/assessments/{course_id}/submit`

Includes three starter learning paths with lesson explanations, practical exercises and deliverables, enrollment, idempotent completion with required learner reflections, three-question knowledge checks, stored assessment attempts and progress. Learners can submit a project only for a completed lesson; an independent reviewer can approve/reject it. Approval adds project-based verified skill evidence to the learner's account. A 67% assessment score is recorded as passed; a learning path is marked completed only after all lessons and a passing assessment. Completion and scores are internal learning records—not accredited certificates or proof of professional competence.

### WORLD TRUST
- `POST /skills/evidence`
- `GET /skills/me`
- `POST /trust/reviews`
- `GET /trust/me`
- `GET /review/queue`
- `POST /review/opportunities/{opportunity_id}/decision`
- `POST /review/learning-projects/{project_id}/decision` (independent reviewer; approved project creates verified skill evidence)
- `POST /review/trust/{review_id}/decision`
- `POST /review/businesses/{business_id}/decision`
- `POST /review/plugins/{submission_id}/decision`

Evidence begins unverified. Review requests enter `pending_review`; an environment-configured reviewer allowlist can approve or reject skill evidence, microbusiness requests and plugin submissions. Decisions are written to an audit table. Duplicate concurrent review decisions are guarded by conditional state transitions. Self-review is blocked for opportunities, skill evidence, microbusiness submissions, plugin submissions and marketplace disputes. Configure `WORLDCORE_EARNING_REVIEWER_IDS` as a comma-separated list of authenticated user IDs. The frontend includes a basic reviewer queue for allowlisted accounts, including practical learning projects, and an in-app notification center for inquiry and review events; a full case-management console, identity-provider verification, accreditation and automated fraud decision are not implemented.

### WORLD WORK and MICROBUSINESS
- Existing Stage 1 marketplace routes remain the source of truth for service listings, buyer demand, matching, provider interest, quotes and internal orders.
- `POST /hub/orders/{order_id}/status`
- `GET /hub/orders/{order_id}/messages`
- `POST /hub/orders/{order_id}/messages`
- `POST /hub/orders/{order_id}/disputes`
- `GET /hub/my/disputes`
- `GET /hub/review/disputes`
- `POST /hub/disputes/{dispute_id}/decision`
- Order workflow: accepted → in progress → delivered → completed, with actor checks for provider/buyer.
- Messaging and disputes are restricted to order participants. The open-dispute queue and resolution endpoint are restricted by `WORLDCORE_MARKETPLACE_REVIEWER_IDS`; order participants cannot resolve their own disputes.
- `POST /microbusinesses`
- `PUT /microbusinesses/{business_id}` (owner-only; draft state only)
- `GET /microbusinesses/me`
- `GET /microbusinesses/public?country_code=CZ&category=design` (approved listings only; omits owner account ID)
- `POST /microbusinesses/public/{business_id}/inquiries` (authenticated customer inquiry)
- `GET /microbusinesses/inquiries/me` (owner-scoped inbox)
- `GET /microbusinesses/inquiries/sent` (sender-scoped inquiry/reply history)
- `POST /microbusinesses/inquiries/{inquiry_id}/reply` (owner-only single reply)
- `POST /microbusinesses/{business_id}/request-publication`

Microbusiness drafts can be edited only by their owner and only before review submission. Publication requests enter `pending_review`; an authorized reviewer can approve/reject the request. Approved entries appear in a privacy-limited public directory. Authenticated customers can send inquiries; only the listing owner can view the inbox and submit one reply per inquiry; the sender can retrieve the reply through their own sent-inquiries history. This is a basic lead inbox, not a full CRM, storefront checkout, legal business registration or tax registration. Existing marketplace data is not duplicated.

### WORLD PLUGIN
- `POST /plugins/submissions`
- `GET /plugins/submissions/me`
- `POST /plugins/submissions/{submission_id}/request-review`

Seller submissions support version, category and pricing metadata. A reviewer can approve a submission for the next package-review phase; executable publication and installation remain disabled pending package upload/scanning, permission review, compatibility checks, licensing and billing.

### WORLD GROWTH
- `GET /growth/me`

Provides account-scoped progress counts and deterministic milestones across reviewed skills, approved opportunities, microbusiness review, learning completion, plugin package-review acceptance, completed provider orders and sent/received/replied business inquiries. An in-app notification center tracks unread/read state for business inquiries/replies, marketplace order status/messages/disputes, and opportunity, learning-project, skill, business and plugin review outcomes. Email, SMS and push delivery are not included. It does not attribute revenue or claim verified commercial outcomes, customer acquisition or income.

## Frontend workspace

The existing React application now includes `frontend/src/EarningPanel.tsx`:
- Sign-in using an existing WORLDCORE account; the bearer token is held in component memory only.
- Learning catalogue with practical lesson content/exercises, enrollment, reflection-gated lesson completion, interactive knowledge checks, project submission and project-review status.
- Skill evidence submission and review request.
- Opportunity submission with moderation status, owner withdrawal, country/language/category/budget filters and opportunity match display with heuristic disclaimer.
- Microbusiness draft creation/editing, editable country/currency, publication-review request, approved public directory, authenticated customer inquiries and owner reply inbox.
- Plugin seller submission and package-review request.
- Sandbox ledger readout and progress milestones.
- Explicit sign-out; no token is persisted to local storage.

The panel is integrated into the existing application shell and conditionally exposes earning moderation and marketplace dispute queues only when the server authorizes the signed-in account. Frontend build and browser verification have not been run.

## Persistence and security boundaries
- Uses SQLite tables with indexes and uniqueness constraints; repeated lesson completion and review requests are idempotent.
- All personal learning, evidence, business and plugin records are scoped to the authenticated user.
- Trust review requests validate that the evidence belongs to the requesting user.
- Platform fee rate is read from server configuration `WORLDCORE_PLATFORM_FEE_BPS` (default 500 basis points, permitted range 0–2000); callers cannot override it. Fee estimates use the currency's zero-, two- or three-decimal minor-unit exponent.
- Fee calculations use decimal rounding. Quotes are estimates only.
- Organization-level tenancy, full reviewer console, identity verification, appeals, retention/export/deletion workflows and production migrations remain release blockers.

## Explicitly not implemented
- No real payment provider SDK or checkout, card charging, escrow, custody, payout, chargebacks or production financial ledger. The local ledger accepts only configured signed sandbox webhook events. It records gross, fee and net amounts in integer minor units with zero-, two- and three-decimal currency handling, rejects event-ID payload reuse, and supports full refunds only. Marketplace order status is an internal workflow and does not indicate payment settlement.
- No actual plugin publishing, execution or paid licensing.
- No public microbusiness storefront or company registration.
- No identity verification or accredited certification.
- No autonomous external opportunity feeds; connectors require source licensing, consent and quality controls.
- No guarantee of work, customers or income.

## Validation status
- External test and release acceptance plan: `world_plugin_hub_x/STAGE_2_TEST_PLAN.md`.
- API and integration test files are committed but **have not been executed**.
- GitHub Actions/workflows have **not** been run.
- No deployment, production migration or public launch has been performed.
- Manual code review, lint, test suite, frontend build, tenant-isolation review, dependency/security review and jurisdiction review remain mandatory before merge. Tests are authored but intentionally unexecuted.
