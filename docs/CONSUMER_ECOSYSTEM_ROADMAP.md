# GLOBALBROKERAI – WORLD CORE X: Consumer Ecosystem Roadmap

## Product direction

The primary commercial direction is a global consumer and small-business ecosystem built on one shared WORLD CORE X platform. The product family is intended for individuals, families, students, freelancers and small companies. Enterprise AI governance remains a separate offer and a shared infrastructure capability.

## Product family

| Product | Primary job | Initial scope |
|---|---|---|
| WORLD AI LIFE | Personal AI workspace | Tasks, notes, planning and controlled AI assistance |
| WORLD MONEY | Personal finance overview | Budgets, expense categories and savings goals; no custody, payments or investment promises |
| WORLD LEARN | Personal learning | Study plans, practice and progress tracking |
| WORLD BUSINESS | Freelancer and small-business workspace | Customers, jobs, offers and task tracking |
| WORLD TRAVEL | Trip planning | Itineraries, checklists and travel budgets |
| WORLD HOME | Household coordination | Shared calendar, lists and household tasks |
| WORLD DOCS | Document productivity | Summaries, translation, extraction and templates |
| WORLD PROTECT | Digital safety assistance | Suspicious-message education, privacy checks and safety checklists |
| WORLD CAREER | Career support | CV drafting, interview practice and skills plans |
| WORLD AUTOMATE | Personal workflow automation | User-approved workflows, triggers and notifications |

## Shared platform services

- One account and identity layer.
- Personal workspaces and organization workspaces with strict tenant separation.
- Product entitlements and a common subscription catalogue.
- Payment provider abstraction; no payment credentials stored by the application.
- Localization framework for language, currency, dates and regional formats.
- Consent, privacy, export and account deletion workflows.
- Usage metering, cost controls and service observability.
- AI provider adapters with explicit routing and no silent paid-provider fallback.
- Accessibility, responsive web application and later mobile distribution.

## Delivery sequence

### Phase 0 — Consumer ecosystem entry point
- Add a public product catalogue with all ten products.
- Provide search, category filters and product detail summaries.
- Clearly label development stages; do not imply that planned products are already available.
- Preserve the existing Free Core and WORLD CORE X workspace.

### Phase 1 — First usable consumer MVP
1. WORLD AI LIFE: authenticated personal workspace, tasks, notes and explicit AI task execution.
2. WORLD DOCS: upload/organize supported documents, summarize and translate through configured providers.
3. WORLD LEARN: learning goals, study plans and practice sessions.

### Phase 2 — Monetization foundation
- Product entitlement model linked to actual implemented features.
- Subscription plans, trials and cancellation lifecycle.
- Payment provider integration after provider, legal and country availability review.
- Receipts, tax handling and customer support workflows.
- Usage caps and clear pricing before purchase.

### Phase 3 — Expansion
- WORLD BUSINESS, WORLD MONEY, WORLD HOME and WORLD TRAVEL.
- WORLD CAREER, WORLD PROTECT and WORLD AUTOMATE.
- Native mobile applications and partner distribution after product validation.

## Commercial and safety constraints

- Prices are hypotheses until validated with real customers.
- No sales, revenue, customer-count or launch guarantees.
- Never sell a capability before it is implemented, tested and enabled.
- WORLD MONEY is initially informational and educational; it must not imply regulated financial advice, custody or execution.
- WORLD PROTECT must not claim to guarantee protection from fraud or cyberattacks.
- Global availability is staged by country after privacy, payment, consumer-protection and other applicable requirements are reviewed.
- Free Core remains free; paid products must not disable or degrade the existing permanent Free Core.

## Current implementation status

- A responsive public catalogue component has been added to the frontend for all ten products.
- Search, category filtering and expandable product details are implemented in that catalogue.
- Product cards identify whether a product belongs to the first development stage or a later stage.
- This catalogue is a frontend discovery surface only. It is not proof that the ten underlying products, billing, global localization or mobile apps are implemented.
- Build and runtime tests have not been executed through this GitHub change. Do not claim production readiness until local validation and security review are complete.
