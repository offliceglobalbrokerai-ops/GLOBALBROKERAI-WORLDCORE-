# GLOBALBROKERAI-WORLDCORE

A modular, local-first intelligence platform designed to run without mandatory paid services.

## Principles

- Local-first execution; no mandatory hosted AI API.
- No automatic fallback to paid providers.
- Ollama integration is optional and explicitly configured.
- SQLite is the default for local development; PostgreSQL is optional.
- Docker and hosted deployment are optional.
- External integrations must be opt-in and document their cost and data handling.

## Project status

The repository contains an incremental local-first implementation. Components are not considered complete until local automated tests and checks pass. GitHub Actions are intentionally not required; use `bash scripts/verify_local.sh` for local verification.

## Planned components

1. WORLDCORE Kernel
2. AI Orchestrator
3. Plugin Engine
4. FastAPI service and persistence layer
5. WORLDCORE IDE (React + TypeScript)
6. PICO Intelligence and analytics
7. Termux installer

## Development

Install the project and development tools with `pip install -e ".[dev]"`. Run `pytest -q` and `ruff check .`.

The local plugin package manager is available as `worldcore-plugins`. See [docs/PLUGIN_PACKAGES.md](docs/PLUGIN_PACKAGES.md) for the package format and commands. Plugin archives are treated as data and are never executed by the installer.

See [docs/ROADMAP.md](docs/ROADMAP.md) for implementation progress.

## Integrated component map

The main repository pins 11 external component repositories as Git submodules.
Their exact pinned revisions, verified contents, integration boundaries and
known limitations are documented in
[docs/COMPONENT_INTEGRATION_MAP.md](docs/COMPONENT_INTEGRATION_MAP.md).
A submodule link is not proof of runtime integration or production readiness.

## WORLDCORE Kernel\n\nThe kernel provides declarative module lifecycle management, deny-by-default capability grants, local SQLite metadata persistence, operational configuration, an in-process event bus and a hash-chained audit journal. Its runtime and security boundaries, recovery behavior and operational checks are documented in [docs/KERNEL_OPERATIONS.md](docs/KERNEL_OPERATIONS.md). The kernel does not execute plugin code or replace identity, tenant authorization, payments or domain-service policy.\n\n## OMEGA central control plane

OMEGA is the supervisory control-plane entry point for WORLDCORE module lifecycle
and operational visibility. It is registered and persisted in the kernel, exposes
a consolidated status report at `GET /omega/status`, and delegates explicit
module enable/disable requests through `POST /omega/modules/{module_id}/enable`
and `POST /omega/modules/{module_id}/disable`. OMEGA cannot disable itself.
The control plane manages declarative module metadata only; it does not execute
module code or claim production readiness. See
[docs/OMEGA_CONTROL_PLANE.md](docs/OMEGA_CONTROL_PLANE.md).


The unified ten-function OMEGA hierarchy (1,000 registered subfunctions), its single control-plane ownership model, runtime boundaries and verification requirements are documented in [docs/OMEGA_UNIFIED_ARCHITECTURE.md](docs/OMEGA_UNIFIED_ARCHITECTURE.md).

## 40-agent fleet

The declarative 40-agent specialist registry is defined in `worldcore/agents.py`
and is visible through `GET /omega/status`. OMEGA remains the authority boundary;
Agent 01 coordinates and Agent 40 independently audits evidence. The bounded
in-memory dispatcher requires an explicitly injected asynchronous handler for
each agent. No AI provider, external API, autonomous shell execution, or
repository write is enabled by merely registering an agent. Durable task
persistence, authenticated task APIs, runtime model adapters and end-to-end
verification remain integration requirements. See
[docs/AGENT_FLEET_X.md](docs/AGENT_FLEET_X.md).

## License

MIT. See [LICENSE](LICENSE).

## Local AI worker

Tasks can be processed explicitly with `worldcore-worker --once` or by starting the local polling worker with `worldcore-worker`. The worker uses only the provider named on each task and never falls back to a paid service. See [docs/WORKER_OPERATIONS.md](docs/WORKER_OPERATIONS.md).

## WORLDCORE IDE frontend

The React + TypeScript dashboard lives in `frontend/`. Start the API separately, then run:

```bash
cd frontend
npm install
npm run dev
```

The Vite development server proxies API calls to `http://127.0.0.1:8000`. Set `VITE_API_BASE_URL` when the backend is hosted at a different explicit address. See [docs/WORLDCORE_IDE.md](docs/WORLDCORE_IDE.md).

## PICO Intelligence

PICO provides deterministic descriptive analytics through `POST /pico/analyze`. It preserves source provenance and does not forecast or make decisions. See [docs/PICO_INTELLIGENCE.md](docs/PICO_INTELLIGENCE.md).

## Termux

On an Android device with Termux installed, run `bash scripts/termux/install.sh` and then `bash "$HOME/GLOBALBROKERAI-WORLDCORE/scripts/termux/start.sh"`. The API listens on loopback only. The supported `worldcore-serve` command refuses non-loopback binding unless `WORLDCORE_API_TOKEN` is set to at least 32 characters; when configured, send `Authorization: Bearer $WORLDCORE_API_TOKEN` on API requests (except `/health`). See [docs/TERMUX.md](docs/TERMUX.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Secure API server

Run `worldcore-serve` to start the API on `127.0.0.1:8000`. To deliberately bind to a non-loopback interface, first set a random secret of at least 32 characters in `WORLDCORE_API_TOKEN`, then run `worldcore-serve --host 0.0.0.0`. All routes except `/health` require the bearer token when configured. Do not expose the API using a direct Uvicorn command because it bypasses the launcher's network-bind guard.

## Entitlements and deployment security

The Free Core and optional Premium catalogue are described in [docs/FREE_CORE.md](docs/FREE_CORE.md). The operator grant allowlist is not a payment or customer licensing system; see [docs/ENTITLEMENT_LIFECYCLE.md](docs/ENTITLEMENT_LIFECYCLE.md) for the distinction between a grant and a completed feature. Deployment tokens, safe network binding and configuration are documented in [docs/DEPLOYMENT_CONFIGURATION.md](docs/DEPLOYMENT_CONFIGURATION.md).

## Organizations and memberships

A local SQLite organization registry supports organization records, membership lookup and role metadata with a last-owner safety invariant. It is not yet an authentication system or tenant-isolation boundary; see [docs/ORGANIZATIONS_AND_MEMBERSHIPS.md](docs/ORGANIZATIONS_AND_MEMBERSHIPS.md).

## Account identity and authentication

The local account API supports registration, login, bearer sessions, profile updates and logout. Passwords are stored as salted PBKDF2 hashes; session tokens are fingerprinted in SQLite. See [docs/ACCOUNT_IDENTITY_AND_AUTH.md](docs/ACCOUNT_IDENTITY_AND_AUTH.md) for security boundaries, email-delivery limitations and deployment requirements.

## MFA security work

MFA is the next identity-security milestone. Its implementation requirements, TOTP enrollment and challenge flow, encrypted secret storage, recovery codes, fail-closed behavior and acceptance tests are specified in [docs/MFA_IMPLEMENTATION_PLAN.md](docs/MFA_IMPLEMENTATION_PLAN.md). The plan is documentation only; MFA is not yet implemented or tested.

## Authenticated organizations

Authenticated accounts can create organizations, list memberships, invite accounts with email-bound single-use tokens, manage roles and inspect audit events. Invitation tokens are returned to the trusted caller; email delivery is not configured. Existing business records are not yet tenant-isolated. See docs/ORGANIZATION_ACCESS.md.

## Tenant-scoped tasks

Organization task endpoints use authenticated membership checks and tenant-filtered SQLite queries. Legacy unassigned tasks are not automatically assigned to a company. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md).

## Tenant-scoped PICO and Intelligence

PICO observations, Intelligence records and graph links support organization-scoped storage and APIs. Cross-organization graph links are rejected. Remaining global intelligence features and legacy endpoints are documented in [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md).

## Intelligence tenant isolation

Organization-scoped Intelligence includes discovery, matching, metadata-only agents, approvals, event history and consent-gated CSV import/export. Tenant-owned records are excluded from legacy global read APIs. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md) for remaining deployment boundaries.

## Organization plugin catalogue

GLOBALBROKERAI WORLDCORE provides an organization-scoped metadata catalogue for plugin declarations, declared capabilities, explicit grants and audit history. It is separate from the local process-wide plugin installer and does not execute plugin code. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md) for the security boundary and remaining runtime work.

## Organization plugin packages

Organization administrators can register plugin metadata and install matching ZIP package versions into an organization-specific local storage area. Package inventory, health checks and uninstall operations are scoped to the organization. SHA-256 integrity and archive safety checks are enforced. Installation is metadata-only: package code is not executed. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md) for API routes and remaining sandbox requirements.

## Kernel operations and diagnostics

The kernel provides `GET /kernel/health` for local SQLite and dependency diagnostics, plus a small persistent non-secret settings store through `/kernel/config`. These settings are not a secrets manager. Capability grants are application-level controls; process isolation still requires an externally configured and reviewed OS sandbox. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Kernel events are additionally recorded in a sequential SHA-256 hash-linked audit journal. Use `GET /kernel/audit` to inspect recent entries and `GET /kernel/audit/integrity` to verify the chain. This is tamper-evident within the local database trust boundary; protected off-host backups and independent security review are still required for production assurance.

## Tenant plugin runtime security

A fail-closed tenant runtime policy checks organization-specific declarations, explicit grants, installed versions and package health before delegation to the external plugin supervisor. Execution is refused without a configured external sandbox launcher. The policy is wired into application state but is not itself an OS sandbox and is not exposed as a public plugin invocation endpoint; see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).


## Global platform architecture

WORLD CORE X is designed as a global platform for individuals, businesses, institutions, software platforms and their customers across jurisdictions. The target architecture, commercial foundations, tenant-isolation requirements, jurisdiction model, regional scaling stages and Free Core guarantees are documented in [docs/GLOBAL_PLATFORM_ARCHITECTURE.md](docs/GLOBAL_PLATFORM_ARCHITECTURE.md). This is a target specification, not a claim that global production scale or complete compliance is already implemented.


## Commercial catalogue

The provider-neutral product catalogue and current sale-readiness states are documented in [docs/COMMERCE_CATALOGUE.md](docs/COMMERCE_CATALOGUE.md) and implemented in [worldcore/commerce_catalog.py](worldcore/commerce_catalog.py). Planned offerings are explicitly blocked from sale; the permanent Free Core remains free.

## Global jurisdiction registry

The versioned country and subnational metadata registry is implemented in [worldcore/jurisdictions.py](worldcore/jurisdictions.py). Its evidence, legal-review, capability-status and coverage boundaries are documented in [docs/GLOBAL_JURISDICTION_REGISTRY.md](docs/GLOBAL_JURISDICTION_REGISTRY.md). Registry metadata does not gate the permanently free core. The registry starts empty and does not claim global jurisdiction coverage.


## Jurisdiction rule approvals

A separate two-person approval ledger records proposed rule changes, prevents self-approval, and retains reviewer decisions. Approval does not automatically activate a rule or certify legal compliance. See [docs/JURISDICTION_GOVERNANCE.md](docs/JURISDICTION_GOVERNANCE.md) and [worldcore/jurisdiction_governance.py](worldcore/jurisdiction_governance.py).

## Jurisdiction rule governance

Versioned jurisdiction rules use evidence and review metadata with fail-safe decisions: missing, unverified, expired or overdue rules require manual review. This registry is separate from Free Core entitlements and does not certify legal compliance. A read-only review schedule reports overdue/upcoming reviews and rule expirations; governance changes also create durable audit-outbox events dispatched idempotently to the kernel hash-chain journal with authenticated actor attribution. The governance API requires authenticated accounts and persisted global roles (`global_admin`, `reviewer`, `auditor`). Protected environment variables `WORLDCORE_JURISDICTION_ADMINS` and `WORLDCORE_JURISDICTION_REVIEWERS` bootstrap existing active account IDs; global administrators manage subsequent role changes through the API. See [docs/JURISDICTION_RULES.md](docs/JURISDICTION_RULES.md) and [worldcore/jurisdiction_rules.py](worldcore/jurisdiction_rules.py).

## ISO country catalogue

The repository includes a 249-entry ISO 3166-1 alpha-2 reference snapshot and an explicit idempotent loader (`worldcore-seed-jurisdictions`). All seeded records remain unverified and do not imply legal, tax, sales or payment approval. See [docs/ISO_3166_COUNTRY_CATALOGUE.md](docs/ISO_3166_COUNTRY_CATALOGUE.md).


## One-command local verification

Run the Python lint, complete Python test suite and frontend production build
without GitHub Actions:

```bash
bash scripts/verify_local.sh
```

See [docs/VERIFICATION.md](docs/VERIFICATION.md).

## Canonical architecture

The complete platform boundary, domain ownership, authority model, deployment profiles, security baseline, AI/agent contract and implementation acceptance gates are defined in [docs/FOUNDATION_ARCHITECTURE.md](docs/FOUNDATION_ARCHITECTURE.md). This is the canonical architecture reference; implementation status must be established by code and test evidence.
