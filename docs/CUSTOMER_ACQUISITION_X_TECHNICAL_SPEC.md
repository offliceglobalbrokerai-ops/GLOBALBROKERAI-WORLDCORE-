# WORLD CORE X — CUSTOMER ACQUISITION X
## Technical specification and implementation contract

**Status:** architecture/specification baseline; not a claim of completed runtime implementation.  
**Target branch:** `worldcore-development`  
**Scope:** organization-scoped customer acquisition built on existing WORLD CORE CRM, Business Sales, tenant access, workflow, plugin and audit foundations.

## 1. Architecture decisions

1. CUSTOMER ACQUISITION X is a domain module inside the existing WORLD CORE application. It is not a second CRM, identity service, billing ledger or permission engine.
2. Existing `CustomerRelationshipStore` remains the canonical owner of people, organizations-as-prospects, lead lifecycle, contact deduplication, consent and CRM event history.
3. Existing `BusinessSalesStore` remains the canonical owner of products, quotes, orders and their sales audit. A converted lead references the CRM entity; accepted quotes and orders reference that CRM entity through `customer_ref`.
4. The organization ID is always resolved from the authenticated account and `TenantAccessService`. Never accept a tenant ID from an untrusted request body.
5. External integrations are installed/authorized through the existing tenant plugin/integration trust boundary. Do not store provider passwords or raw OAuth tokens in acquisition domain tables.
6. AI may classify, summarize, score and draft. It may not send a message, publish a campaign, change a consent state, create a binding quote, or trigger a financial action without the relevant scoped authorization and explicit human approval.
7. Keep local-first/free-core compatibility. No mandatory hosted AI, cloud billing, or remote license check is introduced by this module.
8. All persisted timestamps are UTC ISO-8601. Monetary values use integer minor units plus ISO currency code. All reads and writes are tenant-scoped.

## 2. Existing implementation verified in repository

The inspected `worldcore-development` revision contains:
- `worldcore/crm.py`: `crm_entities`, `crm_consents`, append-only `crm_events`; entity types customer/contact/lead; lead states new/qualified/disqualified/converted/archived; normalized tenant-scoped email deduplication.
- `worldcore/business_sales.py`: products, quotes, orders and append-only sales audit; optimistic version checks and quote-to-order idempotency.
- `worldcore/tenant_access.py` and `worldcore/organization_access.py`: organization membership and role resolution.
- `worldcore/app.py`: organization-scoped CRM and sales routes.
- `worldcore/workflow_engine.py`, AI workflow executor and tenant plugin foundations.

Existing routes include:
- `POST/GET /organizations/{organization_id}/crm/entities`
- `GET /organizations/{organization_id}/crm/entities/{entity_id}`
- `POST /organizations/{organization_id}/crm/leads/{entity_id}/qualify`
- `PUT /organizations/{organization_id}/crm/entities/{entity_id}/consent`
- `GET /organizations/{organization_id}/crm/entities/{entity_id}/audit`
- Sales products, quotes, orders and audit routes under `/organizations/{organization_id}/sales/*`.

These existing contracts must be extended rather than duplicated. No runtime tests were run as part of this audit.

## 3. Domain boundaries and data model

### 3.1 Existing canonical entities — reuse, do not duplicate

**CRM entity / lead**
- `entity_id` UUID string, `tenant_id`, `entity_type`, `display_name`, `email`, `normalized_email`, `company_name`, `phone`, `lifecycle_status`, `source`, `created_by`, timestamps.
- Existing lead lifecycle remains authoritative. Acquisition pipeline stage is a separate sales-process concept and must not overwrite CRM lifecycle status.
- Existing consent record is authoritative for marketing permission. Unknown is not consent.

**Sales quote/order**
- Reuse `customer_ref` to point to a tenant-owned CRM entity ID.
- Do not copy quote totals into analytics as a financial ledger. Analytics reads approved sales records and invoices when available.

### 3.2 New acquisition tables

All new tables include `tenant_id TEXT NOT NULL`; every query filters by tenant. Use UUID primary keys unless stated otherwise.

**`acq_campaigns`**
- `campaign_id`, `tenant_id`, `name`, `objective`, `channel`, `status` (draft|scheduled|active|paused|completed|archived), `budget_minor` nullable, `currency_code` nullable, `starts_at`, `ends_at`, `owner_user_id`, `created_at`, `updated_at`, `version`.
- Unique optional external campaign key per tenant/provider.
- Campaign status transitions are validated; completed/archived campaigns cannot be silently reactivated.

**`acq_sources`**
- `source_id`, `tenant_id`, `source_type` (website|referral|partner|manual|email|advertising|event|import|integration), `name`, `provider_key`, `is_active`, timestamps.
- Unique `(tenant_id, source_type, provider_key)` where provider_key is present.

**`acq_attributions`**
- `attribution_id`, `tenant_id`, `lead_entity_id`, `source_id`, nullable `campaign_id`, `attribution_model` (first_touch|last_touch|manual), `external_click_id_hash`, `landing_path`, `captured_at`.
- A lead can have multiple touchpoints; attribution snapshots preserve the source/model used for reporting.
- Do not store advertising click identifiers in clear text unless necessary and legally justified; prefer keyed hashes.

**`acq_activities`**
- `activity_id`, `tenant_id`, `lead_entity_id`, `activity_type` (call|email|meeting|note|task|status_change|quote_created|message_draft), `subject`, `body`, `occurred_at`, `created_by`, `external_reference`, `created_at`.
- Append-only business history; corrections are new events, not destructive edits.

**`acq_followups`**
- `followup_id`, `tenant_id`, `lead_entity_id`, `assigned_to`, `due_at`, `status` (open|snoozed|done|cancelled), `priority`, `task_text`, `created_by`, timestamps, `version`.
- Index tenant/status/due date and tenant/assignee/status.
- Completion and reassignment use optimistic version checks.

**`acq_scores`**
- `score_id`, `tenant_id`, `lead_entity_id`, `score_value` integer 0..100, `score_band` (low|medium|high), `model_version`, `reason_codes_json`, `evidence_refs_json`, `generated_at`, `generated_by`, `human_override` nullable.
- Scores are advisory, explainable and versioned. They must not be used as the sole basis for legally significant decisions or discriminatory targeting.

**`acq_form_definitions`**
- `form_id`, `tenant_id`, `name`, `public_token_hash`, `field_schema_json`, `source_id`, `campaign_id`, `enabled`, `created_at`, `updated_at`.
- Public tokens are random, hashed at rest, revocable and scoped to one form. No tenant ID is trusted from public submissions.

**`acq_integration_events`**
- `event_id`, `tenant_id`, `provider`, `provider_event_id`, `event_type`, `payload_hash`, `processing_status` (received|processed|failed|ignored), `received_at`, `processed_at`, `error_code`.
- Unique `(tenant_id, provider, provider_event_id)` for webhook idempotency. Do not store full secrets or unnecessary personal data in payload logs.

### 3.3 Constraints and indexes

- Foreign keys must bind tenant-owned records; validate ownership in the same transaction before insert/update.
- Unique indexes: normalized email is already tenant-scoped in CRM; campaign external key; provider event id; form token hash.
- Query indexes: campaigns by tenant/status/start date; attributions by tenant/lead and tenant/campaign; activities by tenant/lead/time; followups by tenant/status/due and tenant/assignee/status; scores by tenant/lead/generated time.
- Use SQLite-compatible migrations consistent with the existing stores. Do not introduce a new ORM or database dependency without a separate architecture decision.
- For writes spanning CRM and acquisition stores, use one database transaction/connection or an outbox with idempotent handlers. Never pretend independent commits are atomic.

## 4. API contract

Prefix: `/organizations/{organization_id}/acquisition`. Existing CRM and sales endpoints remain canonical for entity and quote operations.

### Dashboard and reports
- `GET /dashboard?from=&to=` — counts, conversion rates, response-time percentiles, open followups, campaign cost and attributable revenue where source data exists.
- `GET /reports/funnel?from=&to=&campaign_id=` — counts by funnel stage with explicit denominator and time window.
- `GET /reports/sources?from=&to=` — leads, qualified leads, wins, cost and revenue by source.
- `GET /reports/campaigns/{campaign_id}` — campaign metrics and attribution coverage.

### Campaigns
- `POST /campaigns` — create draft; member or higher.
- `GET /campaigns?status=&limit=&offset=` — viewer or higher.
- `GET /campaigns/{campaign_id}` — viewer or higher.
- `PATCH /campaigns/{campaign_id}` — edit draft; expected_version required.
- `POST /campaigns/{campaign_id}/transition` — admin approval for scheduled/active; state machine enforced.
- `POST /campaigns/{campaign_id}/archive` — admin; audit event required.

### Sources and forms
- `POST /sources`, `GET /sources`, `PATCH /sources/{source_id}` — admin manages, viewer reads.
- `POST /forms`, `GET /forms`, `PATCH /forms/{form_id}`, `POST /forms/{form_id}/rotate-token` — admin manages form definitions.
- `POST /public/acquisition/forms/{public_token}/submissions` — public intake; strict payload size, field allowlist, rate limit, honeypot, origin policy where configured, spam controls and generic response. Resolve tenant through token hash, never through request-supplied tenant ID.

### Lead workbench
- `GET /leads?status=&stage=&source_id=&campaign_id=&assigned_to=&q=&limit=&offset=` — joins CRM lead records with acquisition metadata; viewer or higher.
- `GET /leads/{lead_id}` — CRM entity, attribution, latest score, activities and followups; viewer or higher.
- `POST /leads/{lead_id}/attributions` — member; validate lead/source/campaign tenant ownership.
- `POST /leads/{lead_id}/activities` — member; append activity.
- `GET /leads/{lead_id}/activities` — viewer.
- `POST /leads/{lead_id}/followups` — member.
- `PATCH /followups/{followup_id}` — assigned member or admin; expected_version required.
- `POST /leads/{lead_id}/score` — member requests advisory scoring; return model version, reasons and evidence references. Do not auto-send or auto-disqualify.
- `POST /leads/{lead_id}/convert` — member; controlled CRM lifecycle transition and link to customer record; idempotent.
- `POST /leads/{lead_id}/draft-message` — member; returns a draft only, no send side effect.

### Integrations
- `GET /integrations` — list tenant plugin connection metadata and granted scopes, never credentials.
- `POST /integrations/{provider}/connect` and callback — delegated to existing plugin/OAuth trust boundary; state nonce, PKCE where supported, exact redirect allowlist.
- `POST /integrations/{provider}/webhook` — provider signature verification, timestamp/replay window, idempotency key and event deduplication.
- `POST /integrations/{provider}/sync` — admin-triggered or scheduled bounded sync; rate limits and audit.
- Disconnect/revoke must remove credentials through the connector boundary and retain a non-secret audit record.

All list endpoints use bounded pagination. Mutating endpoints reject unknown fields, validate lengths/enums, return stable error codes and use idempotency keys for retriable external events.

## 5. Screen specification

1. **Acquisition Overview:** KPI cards (new leads, qualified, open followups, quotes, wins), funnel, sources, campaign performance, overdue work. Every metric shows period, denominator and data freshness.
2. **Lead Inbox:** searchable/filterable list, owner, source, campaign, lifecycle status, acquisition stage, score band, next action and due date. Bulk operations require explicit confirmation and per-record authorization.
3. **Lead Detail:** identity, organization, source/attribution, consent state, timeline, notes, quote links, followups, score explanation and audit history. Sensitive fields are masked according to role.
4. **Campaign Builder:** objective, audience criteria, channel, budget/currency, schedule, source tracking, draft preview, approval and pause/stop controls. No publish action before admin approval and provider authorization.
5. **Follow-up Queue:** my tasks, team tasks (role-limited), due/overdue/snoozed/done, reassignment, completion and reminders.
6. **Sources & Integrations:** connected provider, connection owner, granted scopes, health, last sync, disconnect and reauthorization.
7. **Forms & Intake:** field allowlist, preview, source/campaign association, public URL/token rotation, spam/rate-limit status.
8. **Analytics:** funnel, response time, source attribution, campaign spend, cost per lead/customer, quote win rate, attributed revenue and cohort retention where available.
9. **Settings & Permissions:** member roles, campaign approval requirements, retention policy, locale, currency and consent configuration.

Accessibility: keyboard navigation, visible focus, labels, error summaries, responsive mobile layout, no color-only status communication, locale-aware dates/numbers.

## 6. Permissions

Reuse existing organization roles and tenant resolver. Do not create a second role database.

| Action | viewer | member | admin | owner |
|---|---:|---:|---:|---:|
| Read dashboard/leads/campaigns | yes | yes | yes | yes |
| Create/update lead activities and followups | no | yes | yes | yes |
| Create campaign draft | no | yes | yes | yes |
| Approve, schedule, activate or publish campaign | no | no | yes | yes |
| Manage sources, forms and integrations | no | no | yes | yes |
| Change marketing consent | no | no | yes | yes |
| Export personal data / configure retention | no | no | yes | yes |
| Change organization ownership | no | no | no | owner only |

- Consent state changes require evidence reference, actor, purpose, timestamp and source. Revocation/denial blocks marketing sends immediately.
- Sending marketing messages requires both a valid legal basis/consent state for the jurisdiction and a scoped provider grant. A draft is not permission to send.
- A campaign approval is bounded to that campaign, content version, channel, audience definition and schedule; any material change invalidates approval.
- Owner/admin status does not bypass tenant isolation or provider scopes.

## 7. Integration contracts

Provider adapters implement a common interface: `authorize()`, `health()`, `pull_events(cursor)`, `normalize_event()`, `push_draft_or_send(approved_action)`, `revoke()`. Sending is disabled unless the provider explicitly supports it and policy gates pass.

Initial adapter order:
1. Website form intake (local-first, no external account required).
2. CSV import/export with consent and source mapping.
3. Gmail / Microsoft 365 mail metadata and draft creation through OAuth; send remains approval-gated.
4. Google / Microsoft calendar for meeting scheduling.
5. Meta Ads / Google Ads campaign metadata and spend import; no ad spend or publishing without explicit budget approval.
6. WhatsApp Business API only through an authorized business provider and compliant templates.
7. Referral/partner tracking with signed referral identifiers.

Security requirements: OAuth state + PKCE where supported, encrypted token storage in existing connector boundary, least-privilege scopes, webhook signature verification, replay defense, idempotency, rate limits, secret redaction, audit, disconnect/revocation. Never scrape private accounts or bypass provider APIs.

## 8. AI and automation policy

Allowed without external side effects:
- classify lead intent and urgency;
- summarize a lead timeline;
- suggest next action and followup timing;
- draft email/message/quote content;
- explain score factors and missing information;
- summarize campaign results.

Requires explicit approval and execution-time reauthorization:
- send email/message;
- publish campaign or change ad spend;
- create or issue a binding quote;
- export personal data;
- change consent;
- delete/archive a lead in bulk.

Scoring must be explainable, versioned, auditable and based on business-relevant, declared features. Exclude protected/sensitive characteristics and proxies. Provide human override and correction. AI output is untrusted input and must pass schema and policy validation.

## 9. Metrics and definitions

- Lead volume = unique CRM lead entities created in period.
- Qualified rate = leads qualified in period / leads eligible for qualification in the same cohort.
- Quote rate = unique leads with at least one quote / qualified leads in cohort.
- Win rate = accepted quotes / sent quotes in cohort; display cohort window and do not mix quote and lead denominators.
- First-response time = first recorded human/provider response minus first captured timestamp; report median and p90.
- Cost per lead = attributable campaign spend / attributable leads; show unavailable if spend or attribution coverage is missing.
- Customer acquisition cost = attributable acquisition spend / new converted customers; never infer spend from campaign budget.
- Attributed revenue = sum of accepted/fulfilled order totals or issued/paid invoices according to selected definition; label source and status. Revenue is not profit.
- Attribution coverage = leads with valid source attribution / all leads in selected cohort.

Every report exposes date range, timezone, currency, attribution model, sample count, data freshness and missing-data warnings.

## 10. Acceptance tests

### Domain and data
- [ ] Tenant A cannot read, update, score, attribute, export or follow up a Tenant B lead.
- [ ] Existing CRM email deduplication remains case-insensitive and tenant-scoped.
- [ ] Campaign/source/form IDs from another tenant are rejected.
- [ ] Invalid campaign and followup transitions return conflict without partial writes.
- [ ] Optimistic version conflict returns 409 and preserves latest record.
- [ ] Activity/audit history is append-only.
- [ ] Repeated webhook delivery creates one integration event and one normalized activity.
- [ ] Lead conversion is idempotent and links the same canonical CRM entity to sales records.
- [ ] All money calculations use integer minor units and currency matching.

### API and authorization
- [ ] Unauthenticated requests return 401.
- [ ] Viewer cannot create/update or approve.
- [ ] Member cannot approve/publish campaigns, manage integrations or change consent.
- [ ] Admin can manage acquisition settings but cannot cross tenant boundaries.
- [ ] Public form submission cannot choose tenant, source or campaign outside the signed form definition.
- [ ] Unknown request fields and oversized payloads are rejected.
- [ ] Pagination bounds and search limits are enforced.

### Privacy and security
- [ ] Marketing consent unknown/denied/withdrawn blocks sending.
- [ ] Consent update requires evidence and is audited.
- [ ] Public forms enforce rate limits, honeypot and token rotation/revocation.
- [ ] OAuth state/PKCE, webhook signatures and replay defense are tested.
- [ ] Logs and API responses never expose access tokens, secrets or unnecessary personal data.
- [ ] Data export and deletion/retention workflows are documented and tenant-scoped.
- [ ] AI cannot execute side effects from prompt text or untrusted CRM content.

### Workflow and frontend
- [ ] Lead intake appears in the inbox with correct source/campaign.
- [ ] Lead detail shows timeline, consent, attribution, quote and followups.
- [ ] Draft message is not sent until approved.
- [ ] Campaign activation requires admin approval and valid integration scopes.
- [ ] Dashboard metrics match independently calculated fixture data.
- [ ] Missing spend/attribution is shown as unavailable, not zero.
- [ ] UI handles loading, empty, error, permission-denied and stale-data states.
- [ ] Mobile and keyboard accessibility checks pass.

### Quality gates
- [ ] Unit, API, migration, tenant-isolation and integration contract tests pass locally.
- [ ] Frontend TypeScript build and accessibility checks pass locally.
- [ ] No GitHub Actions are added or required.
- [ ] No change is made to `main`.
- [ ] Release only after a local test report records command, environment, commit SHA and pass/fail counts.

## 11. Implementation sequence

**ACQ-0 — contract and audit:** this specification, route inventory, ownership map and baseline test plan.  
**ACQ-1 — acquisition store:** migrations for campaigns, sources, attribution, activities, followups, scores, forms and integration event idempotency.  
**ACQ-2 — API:** organization-scoped routes, Pydantic contracts, tenant checks, role gates, audit and idempotency.  
**ACQ-3 — UI:** acquisition overview, lead inbox/detail, followup queue and campaign builder.  
**ACQ-4 — local intake:** signed public forms, CSV import/export, spam protection and attribution.  
**ACQ-5 — AI assistance:** explainable scoring and draft-only actions using existing orchestration/approval facilities.  
**ACQ-6 — connectors:** OAuth and webhooks through existing plugin boundary, one provider at a time.  
**ACQ-7 — reports and release gate:** metrics, performance, privacy, security and local regression suite.

Do not mark a stage complete because its documentation exists. Completion requires implementation, tests and recorded evidence.
