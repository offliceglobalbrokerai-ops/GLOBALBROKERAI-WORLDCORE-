# GLOBALBROKERAI Business OS customer panel

## Purpose

The Business OS customer workspace is the customer-facing entry point for the business ecosystem. It is designed around **GLOBAL SMART SETUP**: a company describes its operating model once, and the platform uses that profile as the source for configuring compatible modules.

## Frontend implementation

- `frontend/src/BusinessOSPanel.tsx` contains the navigable Business OS workspace and the first GLOBAL SMART SETUP flow.
- `frontend/src/business-os.css` provides the responsive light-blue customer interface.
- `frontend/src/App.tsx` mounts the customer panel alongside the existing local Worldcore control surfaces.

## Screens included

1. Company overview and setup entry point.
2. GLOBAL SMART SETUP multi-section company profile.
3. Company profile and organizational structure.
4. People and proposed access roles.
5. Sales and customer workspace.
6. Finance overview.
7. Projects and work cycle.
8. OMNIOGEN and automation overview.
9. Document structure.
10. Security and access principles.
11. Countries and international operations.
12. Analytics and KPI setup.

## GLOBAL SMART SETUP behavior in this iteration

- Collects organization type, industry, size, country, language, markets, currency, business model, customers, departments, goals, existing tools, automation preference, and security requirement.
- Allows the customer to select modules.
- Builds a visible configuration proposal from the entered profile.
- Requires an explicit customer confirmation before marking the proposal approved.
- Supports a browser-local draft save and JSON export for review.

## Important implementation boundary

This iteration is an interactive frontend prototype. It does **not** create production tenants, user accounts, roles, integrations, financial records, workflows, or enabled services. It does not claim that external systems are connected. The finance, CRM, documents, and analytics screens display explicit waiting states until real data services are integrated.

## Required production follow-up

1. Define a versioned backend schema for the business profile and configuration plan.
2. Persist drafts and approved profiles in tenant-scoped storage with access control.
3. Add a configuration engine that validates module dependencies, country availability, pricing, data requirements, and permissions.
4. Produce a change plan and require explicit approval for sensitive or irreversible operations.
5. Add audit events for profile edits, approvals, generated configuration, and activation.
6. Integrate actual CRM, finance, identity, document, and project services through scoped connectors.
7. Add component tests, API contract tests, accessibility checks, and a production build before release.

## Safety and data handling

Treat user-entered company information as untrusted input. Never infer tax/legal obligations, execute payments, grant permissions, or activate integrations solely from a generated suggestion. Apply least-privilege access, tenant isolation, consent and approval requirements, and auditable changes.
