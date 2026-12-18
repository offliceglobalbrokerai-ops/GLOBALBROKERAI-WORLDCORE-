# Etapa 1 — WORLD GLOBAL ENTRY

## Implemented scope
- Global Entry experience embedded in the public homepage.
- Country/region selector populated from ISO alpha-2 region identifiers, with country labels localized to the selected UI language.
- Five currently implemented UI languages: Czech, English, German, Spanish and French.
- Currency preference selector with mapped country suggestions, a broad ISO-style currency list and manual override.
- Six customer profiles: Personal, Business, Enterprise, Education, Developer and Freelancer.
- Product-area recommendations change with the selected customer profile; planned areas remain explicitly marked as not active.
- Country, language, currency and customer profile are validated, persisted in browser storage and passed into the workspace context.
- Continue action opens the existing WORLD CORE workspace.
- Local Vite proxy includes commerce, entitlements, PICO and intelligence API paths used by the homepage/workspace.
- Responsive layout, visible keyboard focus and reduced-motion handling.

## Important boundaries
- Browser locale is only a language/region hint; it is not proof of physical location.
- Country and currency are user preferences. They do not establish tax residency, legal jurisdiction, payment eligibility or service availability.
- Currency suggestions are populated only for explicitly mapped countries; unmapped markets use a neutral USD preference until the user chooses another currency.
- The current service catalogue remains governed by the existing commerce API. No checkout or product availability is fabricated by this page.
- Selected context is currently stored locally in this browser and read by the existing workspace; it is not yet attached to an authenticated account or server-side country context.
- The five translated languages are the current implemented UI scope; other languages require translation and review before being advertised as supported.

## Local acceptance checklist — to run outside GitHub
- [ ] Run `npm ci` in `frontend/` using the existing lockfile.
- [ ] Run `npm run build` in `frontend/` and resolve all TypeScript/build errors.
- [ ] Start the local backend and frontend; verify the homepage loads without console errors.
- [ ] Verify country list, localized country labels and safe fallback when browser region is missing or unsupported.
- [ ] Verify each of the five language selections updates all Global Entry labels.
- [ ] Verify country changes suggest mapped currencies and that manual currency overrides persist.
- [ ] Verify all six customer profiles produce the expected recommended product areas.
- [ ] Verify selections survive reload and the workspace displays the selected entry context.
- [ ] Verify planned services remain marked planned and are never presented as purchasable.
- [ ] Verify the commerce catalogue API proxy and graceful failure message.
- [ ] Check 320 px, 390 px, 768 px and desktop widths for horizontal overflow.
- [ ] Check keyboard-only navigation, visible focus and reduced-motion preference.

## Test status and restrictions
Implementation is committed to `worldcore-development`. No local build, unit tests or browser acceptance tests have been run as part of this work. Do not trigger GitHub Actions. Keep all verification local/outside GitHub as requested. This stage is prepared for external testing, not certified as passing.