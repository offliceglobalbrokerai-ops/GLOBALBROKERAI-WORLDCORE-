# Free Core Compatibility and Safe Expansion Policy

**Status:** policy and regression-test baseline added; implementation changes are intentionally limited to documentation and tests in this change.
**Applies to:** every backend, frontend, plugin, data, identity, billing, AI, integration and deployment change.

## 1. Non-negotiable Free Core guarantee

The local Free Core remains permanently usable without:
- a subscription, checkout, payment method, invoice or billing account;
- remote licence validation or an external entitlement server;
- a hosted service, paid AI provider or automatic provider fallback;
- a Premium grant, trial, renewal, usage quota imposed by Premium;
- an account sign-in for existing local-only workflows unless that workflow explicitly requires identity for a security boundary.

Free users retain access to their local data and a usable export path. Premium work must not lock, encrypt, hide, delete, degrade, throttle or migrate Free Core data into a paid-only format.

## 2. Current Free Core catalogue

The authoritative IDs are defined in `worldcore/entitlements.py`:
- `kernel.core`
- `database.sqlite`
- `tasks.core`
- `ai.local_ollama`
- `ide.dashboard`
- `pico.basic`
- `intelligence.records`
- `intelligence.graph`
- `intelligence.discovery`
- `intelligence.csv_exchange`

The catalogue is a product declaration, not a claim that every future capability is complete. A Premium grant is not proof of implementation, authorization, security review or production readiness.

## 3. Entitlement architecture

Keep three independent states:
1. **Catalogue:** a stable capability identifier exists.
2. **Grant:** a trusted operator or future verified billing workflow grants an optional capability.
3. **Readiness:** the feature is implemented, integrated, tested, reviewed and explicitly released.

Rules:
- Unknown feature IDs are denied.
- Free IDs always remain enabled and cannot be revoked by Premium configuration.
- Premium defaults to denied.
- Browser input, URL parameters, local storage and client-side tier labels must never grant access.
- Every Premium operation must enforce authorization on the server, including API routes, workers, scheduled jobs, exports and plugin execution.
- UI visibility is never an authorization boundary.
- A grant must not change `implementation_status`.
- Payment provider outages, cancellation, refund or webhook delays must not affect Free Core.
- No silent switch from local AI to a paid provider.

## 4. Safe extension rules

### API and data
- Preserve existing Free routes and response contracts unless a separately reviewed versioned migration is provided.
- Prefer additive fields and additive database migrations.
- Do not rename or remove existing columns, routes, feature IDs or CLI commands as part of Premium work.
- New tables and nullable columns must have safe defaults and must not reassign legacy records to an organization.
- Keep Free local SQLite as a supported path; optional PostgreSQL must not become mandatory.
- Exports of user-owned Free data remain available without payment.

### Frontend
- Keep the Free Core dashboard and local workflows usable when Premium is absent, disabled, misconfigured or unavailable.
- Premium panels may be hidden or shown as unavailable, but must not block Free navigation or startup.
- Do not require a billing SDK, remote licence request or Premium API to render the Free interface.
- Never trust frontend state to authorize an operation.

### AI and integrations
- Local provider selection remains explicit.
- Remote providers and external connectors are opt-in, disclose data transfer and cost, and require appropriate consent.
- No automatic paid fallback.
- Connector failures must not break local records, search, analytics or export.

### Plugins and agents
- Keep untrusted plugin archives inert until publisher trust, signatures, permissions and OS-level sandboxing are independently verified.
- A declared permission is not a grant. A grant is not proof of safe execution.
- Agents cannot expand their own permissions, copy themselves, access unauthorized data, spend money, make binding legal commitments or deploy changes without prior human approval and enforceable controls.
- High-impact actions require scoped, expiring, one-time approval, audit evidence and a stop mechanism.

### Operations
- Keep loopback-only local operation as the default.
- Remote exposure requires strong authentication, TLS termination, network restrictions and a reviewed deployment configuration.
- Backups, restore drills, monitoring and incident response are prerequisites for hosted commercial operation, not prerequisites for local Free Core use.

## 5. Required regression gates for every change

A change is not Free-Core-compatible until the relevant automated checks pass:
1. Free feature IDs and their permanent/no-billing properties remain unchanged.
2. Empty Premium configuration and full valid Premium configuration produce the same Free catalogue.
3. Unknown IDs remain denied.
4. Premium grants do not change Premium implementation readiness.
5. Core health and entitlement discovery work without a billing provider.
6. Existing local SQLite data remains readable after additive schema upgrades.
7. Existing Free API contracts and CLI commands remain compatible.
8. Free data export remains available without Premium.
9. No paid provider is selected implicitly.
10. Frontend build and backend regression suite pass.

Use the repository's manual CI workflow before release. This policy file and its tests are not a substitute for running CI, integration tests, security review or production acceptance.

## 6. Safe implementation order

1. Baseline: run current backend tests, Ruff and frontend production build; record failures before editing.
2. Contract: freeze Free feature IDs and response compatibility with regression tests.
3. Data: add only additive migrations with legacy-data and rollback tests.
4. Authorization: enforce server-side organization and Premium gates at every affected operation.
5. UI: add optional Premium surfaces without making Free startup dependent on them.
6. Integrations: add opt-in connectors with consent, provenance, rate limits and cost ceilings.
7. Commercial layer: only after service readiness, add verified webhooks, idempotency, entitlement ledger, refunds and audit.
8. Release: test clean install, upgrade from existing local DB, export, restore, offline mode and Premium-disabled mode.

## 7. Definition of done

A capability may be called **implemented** only when source code exists and is integrated.
It may be called **tested** only when relevant automated tests have actually passed.
It may be called **verified** only when the evidence is recorded.
It may be called **production-ready** only after security, privacy, reliability, operations and legal reviews appropriate to its risk.

A documentation entry, catalogue item, operator grant or green UI label alone is never sufficient.

## 8. Scope of this change

This change adds the compatibility policy and regression tests only. It deliberately does not alter entitlement behavior, Free routes, database schemas, AI provider routing, package installation, deployment settings or billing. That keeps the existing Free Core behavior unchanged while establishing a gate for future expansion.
