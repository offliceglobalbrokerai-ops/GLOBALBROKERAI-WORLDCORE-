# CUSTOMER ACQUISITION X — implementation status

**Last recorded repository revision:** `worldcore-development` after commit `beb7cca65b2bea2d7fbdea4365529d18343e4255`.
**Branch policy:** development only; `main` unchanged. No GitHub Actions added or required.

## Implemented in source (not yet runtime-verified)

- [x] Technical specification: `docs/CUSTOMER_ACQUISITION_X_TECHNICAL_SPEC.md`.
- [x] SQLite acquisition store: `worldcore/customer_acquisition.py`.
- [x] Campaign records and guarded lifecycle transitions with optimistic versioning.
- [x] Acquisition sources.
- [x] Lead attribution with tenant ownership checks for CRM lead, source and campaign.
- [x] Append-only activity timeline records.
- [x] Follow-up creation, filtered queue reads and versioned updates.
- [x] Integration event idempotency key and duplicate detection.
- [x] Append-only acquisition audit.
- [x] Organization-scoped API routes for campaigns, sources, lead attribution, activities and followups.
- [x] Initial store tests: `tests/test_customer_acquisition.py`.

## Not yet implemented

- [x] Follow-up list API with tenant and assignee filtering.\n- [ ] Follow-up queue UI.
- [ ] Acquisition dashboard and funnel/source/campaign reporting.
- [ ] Lead inbox and lead detail UI integration.
- [ ] Campaign builder UI and approval invalidation on content changes.
- [ ] Public intake forms, signed form tokens, rate limiting, honeypot and spam controls.
- [ ] CSV import/export with consent and source mapping.
- [ ] OAuth provider connections and credential lifecycle through the existing plugin boundary.
- [ ] Signed webhook verification, replay defense and provider-specific normalization.
- [ ] Explainable AI scoring, draft generation and human approval workflow.
- [ ] Consent-aware sending and campaign publishing execution gate.
- [ ] Retention/export/deletion workflows and jurisdiction-specific policy review.
- [ ] API authorization tests and frontend TypeScript/accessibility build.

## Verification status

No local pytest, Ruff, frontend TypeScript build, browser test, migration test or security test has been executed for these commits in this work session. The tests are authored but not evidence of passing tests. Do not mark the module production-ready until the local release gate in the technical specification is satisfied.

## Current authorization limitation

Campaign transitions, source management and follow-up updates are admin-only in the initial API. Member-level draft creation and activity/follow-up creation are enabled; members can read their own follow-up queue. Assignee-only follow-up update authorization is not yet implemented; it must not be widened until membership/assignee checks are added.

## Next implementation order

1. Add list/read operations for followups and acquisition detail.
2. Add API tests for 401/403/404/409 and tenant isolation.
3. Build the acquisition panel and integrate it into Business OS navigation.
4. Implement public intake with abuse controls.
5. Add analytics only after the underlying event and attribution data is complete.
6. Add connectors one provider at a time, beginning with CSV and website forms.
