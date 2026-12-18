# Etapa 1 — WORLD GLOBAL ENTRY

## Implemented scope
- Global Entry experience embedded in the public homepage.
- Country selector populated from ISO alpha-2 region identifiers and localized country names.
- Language selector: Czech, English, German, Spanish and French.
- Currency preference selector with country-based suggestions for mapped markets and manual override.
- Customer profile selector: Personal, Business, Enterprise, Education, Developer and Freelancer.
- Selection persisted locally in browser storage.
- Continue action opens the existing WORLD CORE workspace.
- Free Core is distinguished from planned services; planned services are not represented as purchasable.
- Responsive layout and accessible labels/controls.

## Important boundaries
- Browser locale is only a language/region hint; it is not proof of physical location.
- Country and currency are user preferences. They do not establish tax residency, legal jurisdiction, payment eligibility or service availability.
- Currency suggestions are populated only for explicitly mapped countries; users can override them.
- The current service catalogue remains governed by the existing commerce API. No checkout or product availability is fabricated by this page.
- Selection is stored locally for this browser only. It is not yet attached to an authenticated account or server-side country context.

## Local acceptance checklist
- [ ] Frontend TypeScript production build succeeds.
- [ ] Homepage loads with no browser console errors.
- [ ] All country options render and selection is retained after reload.
- [ ] Language changes the entry experience labels.
- [ ] Currency can be changed manually and is retained after reload.
- [ ] Customer type selection is retained after reload.
- [ ] Continue opens the existing workspace.
- [ ] Mobile widths (320 px, 390 px, 768 px and desktop) have no horizontal overflow.
- [ ] Keyboard navigation and visible focus are usable.
- [ ] Commerce catalogue failure is handled without falsely showing planned products as available.

## Test status
Implementation has been committed to worldcore-development. No local build or browser acceptance tests have been run in this change. GitHub Actions were not triggered. This stage is ready for local verification, not certified as passing tests.