# Entitlement lifecycle and feature readiness

## Three separate states

WORLDCORE keeps three concepts separate:

1. **Catalogue** — a feature identifier exists as a product capability.
2. **Grant** — the backend operator has explicitly allowed that identifier.
3. **Implementation readiness** — the corresponding service has actually been built,
   integrated, secured and verified.

A grant does not install code, create a customer subscription, or make a planned
capability production-ready. The entitlements API exposes grant_enabled and
implementation_status separately to prevent the interface from presenting an
operator grant as a completed service.

## Current Premium catalogue

All currently listed Premium capabilities are marked planned:

- Live intelligence connectors
- Semantic search
- Cross-source entity resolution
- Team collaboration
- Multi-tenant workspaces
- Hosted execution
- Advanced analytics

The environment allowlist WORLDCORE_PREMIUM_FEATURES changes only the
grant_enabled state. It does not change implementation status.

## Safe activation sequence

1. Complete the feature implementation and its data model.
2. Add server-side authorization checks to every route and background operation.
3. Add tenant boundaries where organization data is involved.
4. Add audit events for grant, denial and administrative changes.
5. Write unit, API and integration tests.
6. Review privacy, security, cost and operational failure modes.
7. Only then change the feature readiness metadata from planned to an explicitly
   reviewed state and document the customer-visible scope.

Do not use the UI as an authorization boundary. The backend must enforce access.
Never trust a feature identifier, plan name or grant flag sent by a browser.

## Free Core invariants

Free Core features remain available without payment, remote licence validation,
subscription status, hosted runtime or automatic paid-provider fallback. Future
billing and entitlement work must preserve local access and data export.
