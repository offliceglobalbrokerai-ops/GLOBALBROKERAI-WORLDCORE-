# Stage 2 — WORLD EARNING ENGINE

Status: implementation foundation committed to the Stage 2 development branch.
Validation: not run. GitHub Actions intentionally not run.

## Implemented
- Authenticated opportunity signal intake and filtering by country/category.
- User-owned skill evidence records (portfolio, assessment, certificate, project).
- User-owned microbusiness draft records.
- Personal earning dashboard counts.
- Transparent fee quote endpoint; estimate only, no charge or payout.
- SQLite persistence and indexes, isolated from existing marketplace tables.

## Reused from Stage 1
The marketplace pilot remains in world_plugin_hub_x/api/marketplace.py and supports provider listings, buyer demands, matching, provider interest, quotes and internal orders. This module does not duplicate those records.

## API
All endpoints are under /hub/earning. All except health and fee-quote require the existing WORLDCORE bearer account session.

- GET /hub/earning/health
- POST /hub/earning/opportunities
- GET /hub/earning/opportunities?country_code=CZ&category=web-development
- POST /hub/earning/skills/evidence
- GET /hub/earning/skills/me
- POST /hub/earning/microbusinesses
- GET /hub/earning/microbusinesses/me
- GET /hub/earning/dashboard
- GET /hub/earning/fee-quote?amount=100&currency=EUR

## Boundaries
- Opportunity signals are user-submitted records, not autonomous global market intelligence.
- Skill evidence is self-submitted and marked unverified; it is not a certificate or identity check.
- Microbusiness records are drafts, not company registration or legal/tax advice.
- Fee quote is an estimate; no payment provider, escrow, custody, payout or tax calculation is implemented.
- No income is promised or guaranteed.
- Production requires organization/tenant isolation, moderation, abuse controls, data retention/export/deletion, migrations, payment-provider integration, webhook verification, dispute handling, country-specific legal review and operational monitoring.
- External market data connectors require documented sources, licensing, consent and quality controls.

## Remaining Stage 2 work
1. Organization-aware ownership and access checks across marketplace and earning records.
2. Evidence review workflow and auditable trust decisions.
3. Learning paths, assessments and completion records.
4. Microbusiness onboarding, product/service publishing and customer acquisition.
5. Payment-provider sandbox adapter, webhook idempotency, ledger and reconciliation.
6. Matching by skills, language, country, budget and availability.
7. Privacy-aware analytics, conversion and unit-economics dashboards.
