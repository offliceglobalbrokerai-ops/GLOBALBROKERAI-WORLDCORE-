# WORLDCORE customer activation and global launch

Status: development prototype. No customer acquisition or paid conversion is guaranteed.

## One honest first-use journey
1. Visitor sees one clear offer: WORLD AI + Workspace + PICO. Do not advertise unfinished functionality as ready.
2. Visitor sees pricing and limitations before choosing an account or pilot.
3. Account signs in through the existing authenticated account API. Do not create parallel identity storage.
4. User selects an available local AI provider, creates a task and explicitly runs it.
5. User sees task status and a real result or an actionable failure, not fabricated output.
6. User opens PICO and analyzes their own data, with organization scope where applicable.
7. User can inspect their saved results and decide whether the product is valuable.
8. A future checkout uses a provider-verified payment event to grant a customer licence. Until then, show 'payments unavailable' and do not pretend to accept payments.

## Launch requirements for each country
- Localized and human-reviewed landing page, terms, privacy, support and cancellation policy.
- Verified product, tax and payment eligibility; a country code alone is insufficient.
- Mobile usability, accessible forms, and an end-to-end demo with no fake AI results.
- Confirmed tenant isolation and safe plugin runtime; do not enable unreviewed plugin execution.
- Aggregated funnel reporting with appropriate privacy controls: qualified leads, activated accounts, verified paid accounts, refunds, cancellations and support requests.
- 50 paying customers per country in month one is a target, never a guarantee.

## Local planning feature
- `worldcore/growth_planning.py`: pure arithmetic, no network requests.
- `frontend/public/growth.html`: standalone offline-style planner accessible via the frontend dev server at `/growth.html`.
- `frontend/src/GrowthPanel.tsx`: optional React component for later IDE integration. Not yet mounted in App.
- `tests/test_growth_planning.py`: unit tests, run locally with `pytest -q tests/test_growth_planning.py`.
- At a hypothetical 5% qualified-lead-to-paid rate, 50 paying customers require 1,000 qualified leads per country. At 2%, 2,500. At 10%, 500.

## Explicit non-goals in this iteration
No automated marketing messages, personal-data tracking, paid APIs, GitHub Actions, production checkout, payment credentials, or changes to `main`.

## Release blockers
- Complete the actual customer onboarding in authenticated IDE.
- Verify the real AI task result and PICO workflow end-to-end.
- Add consent-aware aggregate analytics and real conversion measurements.
- Finish secure licensing and verified checkout only after merchant onboarding.
- Review and fix `remove-free-tier` compatibility before merge; preserve operator development access.
