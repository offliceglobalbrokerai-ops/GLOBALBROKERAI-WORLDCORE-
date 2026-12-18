# WORLD CORE X — Master Implementation Map

Date: 2026-12-18
Target branch: `worldcore-development`
Status: implementation control document; not a claim of production completion.

## 1. Product and engineering principles

WORLD CORE X extends the existing GLOBALBROKERAI-WORLDCORE repository. It must not be rebuilt as a second unrelated application.

Binding constraints:
- Preserve the local-first Free Core.
- SQLite remains the default local database; PostgreSQL is optional where deployment needs justify it.
- React, TypeScript and Vite remain the frontend foundation; the existing Python/FastAPI backend remains the service foundation.
- No mandatory paid AI provider, cloud account or hosted service.
- No silent fallback from a local provider to a paid provider.
- External network integrations are opt-in, documented and cost-transparent.
- Plugin metadata registration is not plugin execution. Uploaded archives are untrusted data.
- Keep GitHub Actions manual-only; do not add workflow triggers or run hosted workflows as part of this work.
- Work only on `worldcore-development`; do not modify `main` or production data.

## 2. Shared platform architecture

### Existing foundation
The repository already contains code and documentation for a Python/FastAPI service, SQLite persistence, a local-first kernel, a React/TypeScript IDE, PICO analytics, plugin catalogue and governance, intelligence records, jurisdiction data, and commerce/entitlement declarations.

The exact runtime quality of these parts must be established by tests and review. A file existing is not proof that its behavior is correct or production-ready.

### Shared service contracts
All new modules must use the existing shared foundations:
- Identity and authenticated principal context.
- Organization and tenant membership checks.
- Deny-by-default permission/capability policy.
- Kernel module registry and lifecycle.
- Audit journal for security- and money-sensitive operations.
- Existing database/repository patterns and migrations.
- Existing API error and response conventions.
- Free Core entitlement catalogue.

Do not create a second user table, billing authority, permission system or plugin runtime without an architecture decision and migration plan.

## 3. Product module specifications

### PICO Intelligence
Purpose: explain and summarize user-provided or lawfully connected business information.
MVP: deterministic descriptive analytics, source provenance, filters, saved analyses and export.
Boundary: do not present descriptive statistics as forecasts, professional advice or verified facts without evidence.
Acceptance: provenance retained; malformed input rejected; no data leakage between tenants; repeatable output for deterministic operations.

### AI Workforce
Purpose: coordinate user-authorized repeatable tasks.
MVP: task templates, explicit provider selection, user approval for consequential actions, execution history, cancellation and usage limits.
Boundary: no autonomous payments, legal commitments, account changes or external messages without explicit authorization.
Acceptance: provider never silently changes; permission checks occur at execution time; failures and costs are visible.

### WORLD Marketplace
Purpose: discover and distribute declarative plugins, agent templates and digital products.
MVP: catalogue, publisher profile, version metadata, review status, permission declarations, listing lifecycle and purchase-intent records.
Boundary: do not execute uploaded archives; do not represent planned offerings as purchasable; checkout remains disabled until a real payment integration and entitlement reconciliation are implemented.
Acceptance: package integrity checked; publisher revocation respected; untrusted content rendered safely; only approved/sellable catalogue items can enter checkout.

### WORLD Opportunity
Purpose: organize and match opportunities using explicit user preferences and evidence.
MVP: opportunity records, eligibility criteria, provenance, saved items and explainable matching.
Boundary: no guarantee of employment, funding, contract award or income.
Acceptance: matching reasons visible; expired and withdrawn listings handled; personal data access authorized.

### Business Builder
Purpose: help users prepare and organize business operations.
MVP: business profile, checklists, draft plans, templates, task tracking and export.
Boundary: generated materials are drafts; tax, legal and regulated advice requires qualified review.
Acceptance: user retains control of submissions; country-specific requirements are versioned and clearly sourced.

### Developer Hub
Purpose: provide documented APIs, SDK examples, plugin manifest validation and developer onboarding.
MVP: API catalogue, versioned schemas, local examples, compatibility checks and sandbox guidance.
Boundary: never encourage executing untrusted code in the API process.
Acceptance: examples run against documented contracts; breaking changes are versioned.

### WORLD Education
Purpose: connect learning with practical projects and demonstrable skills.
MVP: learning paths, lessons, exercises, progress records and project portfolio.
Boundary: completion badges are not accredited qualifications unless a recognized issuer explicitly provides them.
Acceptance: content attribution, progress persistence, accessible UI and clear assessment criteria.

### Enterprise
Purpose: provide organization-level governance and administration.
MVP: organization membership, role administration, audit export, usage visibility and policy configuration.
Boundary: enterprise readiness requires verified tenant isolation, operational controls and contractual/privacy review.
Acceptance: server-side organization membership checks; auditable admin changes; tenant isolation tests.

### Global and jurisdiction layer
Purpose: support language, currency, country configuration and localized compliance requirements.
MVP: locale and currency preferences, ISO country registry, jurisdiction metadata and explicit regional feature availability.
Boundary: a country code or currency format check is not legal, tax, sanctions or payment eligibility validation.
Acceptance: source and update date recorded; rules are versioned; unknown jurisdictions fail closed for regulated capabilities.

## 4. Cross-cutting engineering requirements

Every module must declare:
1. Stable module ID and semantic version.
2. Owner and lifecycle status.
3. User stories and explicit non-goals.
4. API and event contracts.
5. Data ownership and retention.
6. Required permissions and tenant context.
7. Failure, timeout and retry behavior.
8. Audit events.
9. Unit, API, integration and security tests.
10. Rollback and migration plan.

## 5. Implementation order

P0 — protect and verify existing foundations:
- Repository inventory and baseline test run.
- Kernel and plugin threat-model review.
- Identity, organization and tenant authorization review.
- Database migration and backup review.

P1 — first sellable, narrow products:
- PICO paid-workspace packaging only after the actual paid value is implemented.
- Business Workspace templates and workflow tools.
- Developer-facing plugin validation and API documentation.
- Manual invoicing/contract sales only where delivery is defined and supported.

P2 — marketplace and agent workflows:
- Marketplace review and publisher trust.
- Agent templates and controlled execution.
- Usage metering and cost visibility.
- Payment provider integration and entitlement reconciliation.

P3 — international scale:
- Jurisdiction-specific availability.
- Localization and currency display.
- Regional integrations and enterprise controls.
- Operational monitoring, support and incident response.

## 6. Status vocabulary

PLANNED = accepted idea.
SPECIFIED = requirements and contracts documented.
IN DEVELOPMENT = source implementation underway.
IMPLEMENTED = source exists and code review completed.
TESTED = required automated tests executed and passed.
VERIFIED = integration and acceptance evidence reviewed.
PRODUCTION = deployed, monitored and supported.

Never upgrade status based only on documentation or generated source files.
