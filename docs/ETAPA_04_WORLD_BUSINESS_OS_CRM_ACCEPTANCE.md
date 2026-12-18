# WORLD BUSINESS OS — CRM domain acceptance extension

Status: implementation committed; all scenarios are pending external execution.
Branch: `worldcore-development`.

## Delivered
- Typed tenant-scoped CRM entities: customer, contact and lead.
- Case-insensitive normalized email uniqueness per organization across all three entity types.
- Duplicate errors include the existing entity reference for safe UI resolution; no cross-tenant lookup.
- Controlled lead transition from `new` to `qualified`.
- Purpose-specific consent records for marketing and service updates.
- Recorded consent decisions require an evidence reference.
- Append-only CRM event history for entity creation, lead qualification and consent changes.
- Tenant-scoped listing, filtering, search, detail and audit retrieval.
- Existing organization membership authorization is reused at API boundaries.

## API
- `POST /organizations/{organization_id}/crm/entities`
- `GET /organizations/{organization_id}/crm/entities`
- `GET /organizations/{organization_id}/crm/entities/{entity_id}`
- `POST /organizations/{organization_id}/crm/leads/{entity_id}/qualify`
- `PUT /organizations/{organization_id}/crm/entities/{entity_id}/consent`
- `GET /organizations/{organization_id}/crm/entities/{entity_id}/audit`

## Boundaries
- This is not a full CRM sales automation suite; no email campaigns, external enrichment, identity resolution across tenants, contact merge, scoring model or pipeline forecasting.
- Consent evidence references are stored but not cryptographically verified; retention, lawful basis and regional privacy policy require jurisdiction-specific governance.
- Lead qualification is not automatic customer conversion.
- No external connector or outbound communication is triggered.

## External acceptance
- [ ] Case-insensitive duplicate email is rejected within one organization.
- [ ] Same email can exist in a separate organization without revealing cross-tenant data.
- [ ] Invalid email and unsupported entity types are rejected.
- [ ] Only new leads can be qualified.
- [ ] Consent decisions require evidence; unknown state may be recorded without evidence.
- [ ] Consent and audit retrieval remain tenant-scoped.
- [ ] CRM event history rejects UPDATE and DELETE.
- [ ] Viewer/member/admin role boundaries are validated through API.
- [ ] Concurrent duplicate creation is resolved by the database uniqueness constraint.
- [ ] Retention, privacy, accessibility and performance are externally reviewed.

No build, test, browser, security scan or GitHub Actions workflow was run.

## Frontend acceptance
- [ ] Customer, contact and lead navigation entries open the specialized CRM workspace.
- [ ] Create and search operations update the organization-scoped CRM list.
- [ ] Selecting an entity loads its current detail and consent state.
- [ ] Lead qualification updates the lifecycle state and is unavailable for non-new leads.
- [ ] Consent decisions submit an evidence reference and refresh the displayed state.
- [ ] A user without organization admin rights receives a denial when updating consent.
- [ ] Duplicate email errors are legible and do not expose cross-tenant information.
- [ ] Responsive layout, keyboard access and screen-reader labels are externally verified.
