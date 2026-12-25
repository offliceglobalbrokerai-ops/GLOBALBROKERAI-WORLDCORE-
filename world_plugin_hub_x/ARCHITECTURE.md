# Technical architecture

## 1. Architecture principles

- Extend GLOBALBROKERAI-WORLDCORE; preserve its kernel, AI orchestration, plugin metadata and tenant-scoped capabilities.
- Modular monolith first; split services only when scale, isolation or team ownership justify it.
- API-first contracts and versioned endpoints.
- SQLite for local development; production database requires migrations and operational review.
- Deny-by-default permissions and explicit consent for integrations.
- No secrets in source control.
- No third-party plugin code execution without a reviewed OS sandbox.
- Payment credentials and card data stay with PCI-compliant payment providers.

## 2. Logical modules

| Module | Responsibility | Initial boundary |
|---|---|---|
| Identity | Accounts, sessions, MFA, profiles | Extend existing WORLDCORE identity |
| Organisation | Memberships, roles, tenant boundaries | Extend existing organisation APIs |
| Catalogue | Services, products and module metadata | Public catalogue API |
| Opportunity | Buyer requests and opportunity records | Initial SQLite API foundation |
| Matching | Skill, language, location and availability matching | Planned |
| Learning | Courses, assessments and skill evidence | Planned |
| Marketplace | Listings, orders, fulfilment and disputes | Planned |
| Trust | Verification, reviews, fraud signals and appeals | Planned |
| Billing | Plans, metering and entitlements | Integrate payment provider |
| Payments | Provider checkout, webhooks, payouts and reconciliation | No direct custody in initial release |
| Infrastructure | Cloud, compute, hosting, VPN provider adapters | Provider integrations first |
| Plugin marketplace | Publisher, package scan, signatures and catalogue | Reuse inert plugin package controls |
| Analytics | Demand, conversion, retention and margin | Aggregated, privacy-aware events |
| Localisation | Languages, currencies, country availability and legal rules | Planned |

## 3. Data ownership

Every business record must have an explicit owner and, where applicable, an organisation/tenant identifier. Tenant-scoped queries must enforce membership and role checks in the service layer. Never infer tenant ownership from user-supplied request fields alone.

Sensitive data categories require data minimisation, retention limits, access logging and deletion/export workflows.

## 4. Integration pattern

Each external provider adapter must declare:
- Provider and service category
- Supported countries and currencies
- Required permissions/scopes
- Data sent and received
- Pricing and usage limits
- Failure and timeout behaviour
- Data retention and deletion behaviour
- Webhook signature verification
- Exit and migration path

Provider outages must not silently route data to an unapproved provider or incur undisclosed costs.

## 5. API conventions

- Prefix public API routes with `/v1`.
- Use stable identifiers, UTC timestamps and explicit currency codes.
- Validate all inputs and impose request-size/rate limits.
- Return structured error codes without leaking secrets or internal traces.
- Make write operations idempotent where retries are possible.
- Record audit events for security-sensitive changes.
- Use pagination for collections.
- Require authentication and authorisation for private resources.

## 6. Deployment topology

Development:
- FastAPI application
- Local SQLite database
- Optional local AI provider
- Vite frontend from existing WORLDCORE IDE

Production target (not yet implemented):
- Managed PostgreSQL with backups and tested restore
- Stateless API workers
- Background queue for matching, notifications and provider events
- Object storage for user files with malware scanning
- CDN and WAF
- Centralised metrics, logs and alerting
- Secrets manager and key rotation
- Separate staging and production environments
- Disaster recovery plan and incident response process
