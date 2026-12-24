# GLOBALBROKERAI-WORLDCORE

A modular, local-first intelligence platform designed to run without mandatory paid services.

## Principles

- Local-first execution; no mandatory hosted AI API.
- No automatic fallback to paid providers.
- Ollama integration is optional and explicitly configured.
- SQLite is the default for local development; PostgreSQL is optional.
- Docker and hosted deployment are optional.
- External integrations must be opt-in and document their cost and data handling.

## WORLDCORE Kernel — standalone operations

Install the package and initialize its local SQLite state:

```bash
python -m pip install -e ".[dev]"
worldcore-kernel init
worldcore-kernel status
worldcore-kernel modules
worldcore-kernel audit verify
```

The database defaults to `data/worldcore.db`. Override it with
`--database /path/to/worldcore.db` (before the subcommand) or
`WORLDCORE_DATABASE_PATH`. The CLI emits machine-readable JSON and returns a
non-zero exit code when initialization, health checks or audit verification fail.
It manages metadata and diagnostics only; registering a module never imports
or executes its code. The API remains available through `worldcore-serve`.

## Kernel execution gateway

The kernel exposes a fail-closed library gateway that checks enabled-module capability grants, accounts explicit resource reservations, validates finite JSON payloads, and delegates execution only to the configured external sandbox supervisor. It is not a public plugin invocation endpoint and does not provide OS isolation itself. See [docs/KERNEL_EXECUTION_GATEWAY.md](docs/KERNEL_EXECUTION_GATEWAY.md) and [docs/PLUGIN_SANDBOX.md](docs/PLUGIN_SANDBOX.md).

## Durable kernel worker supervision

Kernel execution requests now require an explicit tenant identity. The durable execution supervisor stores lifecycle state and request fingerprints in SQLite, prevents duplicate execution IDs, records outcomes in the audit chain, and marks in-flight jobs interrupted after restart without automatic replay. See [docs/KERNEL_EXECUTION_GATEWAY.md](docs/KERNEL_EXECUTION_GATEWAY.md).

## Project status

The repository contains an incremental local-first implementation.
Components are not considered complete until the relevant local automated
tests pass. GitHub Actions are not required or used for this project.

## Planned components

1. WORLDCORE Kernel
2. AI Orchestrator
3. Plugin Engine
4. FastAPI service and persistence layer
5. WORLDCORE IDE (React + TypeScript)
6. PICO Intelligence and analytics
7. Termux installer

## AI Workforce reliability and recovery

The local AI task worker supports durable bounded retries, lease heartbeats,
cooperative cancellation, and metadata-only dead-letter records. Personal and
organization APIs expose scoped cancellation and dead-letter listings. OMEGA
reports the active reliability policy without exposing task content. See
[docs/AI_WORKFORCE_RELIABILITY.md](docs/AI_WORKFORCE_RELIABILITY.md),
[docs/TASK_WORKER.md](docs/TASK_WORKER.md), and
[docs/OMEGA_CONTROL_PLANE.md](docs/OMEGA_CONTROL_PLANE.md).

## Database schema migrations

Shared SQLite schema upgrades are tracked in `worldcore_schema_migrations` with version, name and checksum. Additive migrations cover task ownership, MFA session state, account localization preferences, AI Personal X consent/confirmation records, and task worker lease/reliability metadata. They are applied atomically when their owning tables are initialized; missing prerequisite tables are deferred. See [docs/DATABASE_MIGRATIONS.md](docs/DATABASE_MIGRATIONS.md).

## Local verification

No GitHub Actions are required. Run the full local compile, Ruff and pytest sequence with [scripts/verify_local.sh](scripts/verify_local.sh). See [docs/LOCAL_VERIFICATION.md](docs/LOCAL_VERIFICATION.md) for Termux/Ubuntu usage.

## Development

Install the project and development tools with `pip install -e ".[dev]"`. Run `pytest -q` and `ruff check .`.

The local plugin package manager is available as `worldcore-plugins`. See [docs/PLUGIN_PACKAGES.md](docs/PLUGIN_PACKAGES.md) for the package format and commands. Plugin archives are treated as data and are never executed by the installer.

See [docs/ROADMAP.md](docs/ROADMAP.md) for implementation progress.

## WORLD BUSINESS OS — Sales

Organization-scoped products, typed quote snapshots and order lifecycle APIs are documented in [the Stage 4 sales acceptance plan](docs/ETAPA_04_WORLD_BUSINESS_OS_SALES_ACCEPTANCE.md). These APIs do not process payments or calculate statutory taxes.

## AI PERSONAL X

The provider-neutral integration catalogue, authenticated per-account scope consent, one-time server-bound action confirmations, command planner, OAuth PKCE primitives and fail-closed voice/screen contracts are documented in [docs/AI_PERSONAL_X_INTEGRATIONS.md](docs/AI_PERSONAL_X_INTEGRATIONS.md) and implemented in [worldcore/personal/](worldcore/personal/). Assistant plans are not executed: provider OAuth callbacks, live account connections, native Android/Windows capture and control adapters remain unimplemented; catalogue entries and local consent do not imply connectivity.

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

A local SQLite organization registry supports organization records, membership lookup and role metadata with a last-owner safety invariant. Authenticated account sessions and tenant-scoped service checks protect organization routes; owner/admin accounts must complete MFA before accessing ordinary account or organization APIs. See [docs/ORGANIZATION_ACCESS.md](docs/ORGANIZATION_ACCESS.md).

## Account identity and authentication

The local account API supports registration, login, bearer sessions, profile updates and logout. Passwords are stored as salted PBKDF2 hashes; session tokens are fingerprinted in SQLite. See [docs/ACCOUNT_IDENTITY_AND_AUTH.md](docs/ACCOUNT_IDENTITY_AND_AUTH.md) for security boundaries, email-delivery limitations and deployment requirements.

## Account MFA

The account service includes local TOTP enrollment, AES-256-GCM encrypted secret storage, single-use login challenges, salted recovery-code hashes, replay protection and security-sensitive reauthentication. Configure `WORLDCORE_MFA_ENCRYPTION_KEY` out of band as URL-safe base64 for 32 random bytes before enabling MFA. Tests are added but not yet executed; see [docs/MFA_IMPLEMENTATION_PLAN.md](docs/MFA_IMPLEMENTATION_PLAN.md) for remaining production gates.

## Authenticated organizations

Authenticated accounts can create organizations, list memberships, invite accounts with email-bound single-use tokens, manage roles and inspect audit events. Invitation tokens are returned to the trusted caller; email delivery is not configured. Existing business records are not yet tenant-isolated. See docs/ORGANIZATION_ACCESS.md.

## Personal and tenant-scoped tasks

Personal task creation, listing, reading and execution require an authenticated account and filter by immutable owner ID. Organization task endpoints require membership and filter by tenant ID. Legacy tasks with no owner or tenant are not exposed through personal APIs and are not automatically assigned to a company. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md).

## Tenant-scoped PICO and Intelligence

PICO observations, Intelligence records and graph links support organization-scoped storage and APIs. Cross-organization graph links are rejected. Remaining global intelligence features and legacy endpoints are documented in [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md).

## Intelligence tenant isolation

Organization-scoped Intelligence includes discovery, matching, metadata-only agents, approvals, event history and consent-gated CSV import/export. Tenant-owned records are excluded from legacy global read APIs. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md) for remaining deployment boundaries.

## Organization plugin catalogue

GLOBALBROKERAI WORLDCORE provides an organization-scoped metadata catalogue for plugin declarations, declared capabilities, explicit grants and audit history. Tenant plugin execution is now dispatched through the durable Kernel Worker Pool and Execution Supervisor; it remains fail-closed unless an operator-reviewed sandbox launcher is configured. The global process-wide plugin installer remains a separate local tool. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md) for the security boundary and remaining runtime work.
