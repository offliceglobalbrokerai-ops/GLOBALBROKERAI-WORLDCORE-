# Delivery roadmap

Status: foundation branch. Items below are planned unless explicitly marked implemented in the code.

## Phase 0 — foundation
- [x] Product definition and target user roles
- [x] Service catalogue and modular architecture
- [x] Initial FastAPI catalogue and opportunity register
- [x] Basic automated API tests
- [x] Business model and unit economics
- [x] Security and regulatory boundaries
- [ ] Run CI on this branch and resolve all failures (not yet executed)

## Phase 1 — first commercial pilot
- [x] Reuse existing WORLDCORE account bearer sessions for marketplace routes
- [ ] Organisation and tenant authorisation on every private route
- [x] Initial personal-account buyer requests and provider service listings (pilot scope only)
- [ ] Provider/business profiles and organization-level tenant authorization
- [ ] Advanced matching by verified skills, location, language and availability (current pilot matches category only)
- [x] Initial quote submission and buyer acceptance record (no payment settlement)
- [ ] Full order lifecycle, cancellation, completion and disputes
- [ ] Payment-provider sandbox integration and signed webhooks
- [ ] Seller onboarding, verification and payout reconciliation
- [ ] Admin moderation and abuse reporting
- [ ] Pilot with one narrow service category and one launch country

## Phase 2 — learn-to-earn
- [ ] Course and practical project catalogue
- [ ] Skill evidence and portfolio
- [ ] Assessment integrity and issuer verification
- [ ] Opportunity Radar with source provenance and confidence
- [ ] Matching explanation and user controls
- [ ] Track learning-to-first-transaction conversion

## Phase 3 — creator and developer economy
- [ ] Digital goods and plugin storefront
- [ ] Publisher onboarding and revenue share
- [ ] Signed packages, malware scanning and sandbox
- [ ] Usage metering, refunds and licence enforcement
- [ ] Developer APIs and webhooks

## Phase 4 — infrastructure marketplace
- [ ] Cloud storage provider adapters
- [ ] VPS and hosting provider adapters
- [ ] Compute and database catalogue
- [ ] VPN provider partnerships
- [ ] Usage caps, abuse handling and service health
- [ ] Country availability and data-residency controls

## Phase 5 — global scale
- [ ] Local payment methods and payout coverage
- [ ] Localised support and documentation
- [ ] Country-specific legal and tax review
- [ ] Multi-region deployment and disaster recovery
- [ ] Independent penetration test and privacy review
- [ ] Unit economics proven by customer cohorts

## Definition of done

A module is complete only when code, tests, documentation, access controls, operational monitoring, recovery behaviour and applicable legal/provider approvals are in place. A roadmap checkbox is not proof of production readiness.
