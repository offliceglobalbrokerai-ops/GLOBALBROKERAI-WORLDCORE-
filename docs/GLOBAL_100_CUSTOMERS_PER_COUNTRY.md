# GLOBALBROKERAI: 100 paying business customers per country in launch month

**Business target, not guarantee:** 100 distinct verified paying organizations in the first 30 days after a country is activated. A country must be explicitly approved for launch; global readiness does not imply every country is commercially or legally enabled. Prior planning target of 50 is superseded by 100.

## Offer and acquisition funnel
1. Landing page localized to the selected country: real B2B opportunities, clearly identified founder, scope, trust and transparent paid-access terms. Do not display invented buyers, data offers or success statistics.
2. Entry points: 'I own licensable data', 'I seek licensed AI data', 'I need a business partner', 'I need enterprise AI'.
3. Capture company name, country, business email, interest, permissions to contact, source/campaign and a case ID. Do not collect datasets at lead capture.
4. Qualify: company identity, buyer requirements, seller authority, dataset rights, cross-border restrictions, expected value and suitability. Do not present unverified suppliers as contracted.
5. Present a specific priced offer: paid division access, separately disclosed qualified introduction, or contracted sourcing deliverable. No charge for a promised lead without agreed terms.
6. Contract, payment-provider confirmation and organization verification precede marking the organization as paying. No live payment integration is implemented here.
7. Retention: deliver service, measure usage and renewal; keep contract and consent audit trails.

## Metrics
Per country: leads, meetings, qualified opportunities, offers, verified distinct paying organizations, remaining to 100, conversion where denominator is nonzero, acquisition cost if real spend is entered, refunds and cancellations. A paid organization is counted once per country in the first 30 days, only when an actual payment has settled and verification is complete. Never treat an introduction or signed proposal as a paying customer.

## Code
`worldcore/country_acquisition.py` provides `CountryLaunch`, `CustomerEvent`, and `launch_report` for offline calculations; tests in `tests/test_country_acquisition.py`. It does not contact customers, verify payments, send messages, or implement a database/API. Payment events must come from a future authenticated, verified billing system. Country codes are syntax checked only.

## Delivery gates
P0: tenant-scoped auth and CRM storage; country activation and eligibility; contact-consent evidence; offer and contract states; billing adapter with idempotency and verified settlement; event audit; access controls; local tests. P1: regional acquisition pages, translation, lead routing, pipeline analytics, sales staff dashboard. P2: partner referral attribution, automated reminders subject to communication rules, A/B experiments and regional connectors. Keep paid services and GitHub Actions disabled in development. No merge to main before tests, legal review and integration.

## Compliance
Do not move or expose training datasets until licensing, copyright, privacy and transfer reviews are complete. Do not assume 100 customers will be acquired or that all markets share the same rules. Existing Asia Bridge workflow is an offline prototype only.
