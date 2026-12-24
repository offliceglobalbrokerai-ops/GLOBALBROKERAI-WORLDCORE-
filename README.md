# GLOBALBROKERAI-WORLDCORE

A modular, local-first intelligence platform designed to run without mandatory paid services.

## Principles

- Local-first execution; no mandatory hosted AI API.
- No automatic fallback to paid providers.
- Ollama integration is optional and explicitly configured.
- SQLite is the default for local development; PostgreSQL is optional.
- Docker and hosted deployment are optional.
- External integrations must be opt-in and document their cost and data handling.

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

## OMNIOGEN product entry point

OMNIOGEN is the customer-facing product identity for the standalone system core. The existing Python distribution name and internal `worldcore` modules remain unchanged for compatibility. Installing the project exposes an `omniogen` command as the branded entry point to the guarded local API service; it uses the same loopback-first host validation as `worldcore-serve`. This command is a service launcher, not yet a complete desktop Control Center or graphical installer. See [the OMNIOGEN product and global release charter](docs/omniogen/00_PRODUCT_AND_GLOBAL_RELEASE_CHARTER.md) and [the global software terms baseline](docs/omniogen/01_GLOBAL_SOFTWARE_TERMS_BASELINE.md). The working brand has not yet passed trademark clearance, and the legal draft is not approved for customer acceptance.

## OMNIOGEN — standalone system core

**OMNIOGEN** is the customer-facing product name for the standalone system core
formerly described in this repository as the GLOBALBROKERAI Kernel. OMNIOGEN
can be integrated into WORLDCORE or distributed as an independently installed
and managed product. The core runtime, OMNIOGEN Control Center and commercial
distribution/licensing package are separate deliverables.

The existing Python package, import paths, database schema and internal module
identifiers under `worldcore/kernel/` remain unchanged during the branding
transition to preserve compatibility. They are implementation identifiers,
not the customer-facing product name. Kernel module lifecycle, tenant-aware
capability policy, durable execution coordination, local persistence, audit,
health, Self-Doctor, Repair Planner and the read-only Recovery Manager foundations remain in that package. The Recovery Manager is exposed to authorized operators through `GET /kernel/recovery-assessment` and is also surfaced in the OMNIOGEN Runtime Control Center. It reports stale executions and quarantined repair plans without replaying jobs, restoring databases or running repairs automatically. See [the OMNIOGEN Kernel Recovery Manager chapter](docs/kernel-completion/35_OMNIOGEN_KERNEL_RECOVERY_MANAGER.md). The Repair Planner can use a versioned AES-256-GCM snapshot codec with plan/operation-bound associated data and an operator-supplied keyring; configuration is documented in [OMNIOGEN Recovery Snapshot Encryption](docs/kernel-completion/36_OMNIOGEN_RECOVERY_SNAPSHOT_ENCRYPTION.md). Tenant operational preferences are stored in isolated, audited namespaces per tenant; see [OMNIOGEN Tenant-Isolated Configuration](docs/kernel-completion/37_OMNIOGEN_TENANT_CONFIG.md
- [OMNIOGEN execution identity input boundary](docs/kernel-completion/38_OMNIOGEN_EXECUTION_IDENTITY_BOUNDARY.md)).

The customer Control Center is management tooling; it is not the core runtime.
The local metadata/governance core does not claim that third-party plugin code
is safely isolated. Plugin execution remains fail-closed unless the required
host OS sandbox controls are configured and independently verified.

Offline Ed25519 license verification and issuance, signed versioned revocation
snapshots, local persistence, admin-only license API endpoints and a Control
Center License Manager are implemented as source foundations. They remain unverified by local test execution and do
not provide protected full-database rollback resistance, anti-clock-rollback,
online activation, machine binding, payment integration, or complete enforcement
across every paid service. No global legal approval or commercial release is
claimed. See the [OMNIOGEN revocation design](docs/omniogen/04_SIGNED_OFFLINE_LICENSE_REVOCATION.md)
and [licensing readiness matrix](docs/kernel-completion/32_KERNEL_LICENSE_READINESS_MATRIX.md).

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

The account service includes local TOTP enrollment, AES-256-GCM encrypted secret storage, single-use login challenges, salted recovery-code hashes, replay protection and security-sensitive reauthentication. Organization owners and administrators are restricted to MFA security endpoints until they complete enrollment. Configure `WORLDCORE_MFA_ENCRYPTION_KEY` out of band as URL-safe base64 for 32 random bytes before enabling MFA. Tests are added but not yet executed; see [docs/MFA_IMPLEMENTATION_PLAN.md](docs/MFA_IMPLEMENTATION_PLAN.md) for remaining production gates.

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


## Plugin publisher trust and signing

Tenant package publisher trust supports Ed25519 signature verification, key activation/revocation and tenant package signature checks. Global/local plugin trust and publisher lifecycle remain separate work; see [docs/PLUGIN_TRUST_AND_SIGNING.md](docs/PLUGIN_TRUST_AND_SIGNING.md).

## Organization plugin packages

Organization administrators can register plugin metadata and install matching ZIP package versions into an organization-specific local storage area. Package inventory, health checks and uninstall operations are scoped to the organization. SHA-256 integrity and archive safety checks are enforced. Installation remains metadata-only. A separate tenant execution API now uses durable kernel workers, but refuses to run until the external sandbox launcher is explicitly marked reviewed. See [docs/TENANT_ISOLATION.md](docs/TENANT_ISOLATION.md) for API routes and remaining sandbox requirements.


## Kernel resource accounting\n\nThe kernel includes an in-memory, thread-safe resource quota accountant with explicit per-module CPU-unit and memory-MiB reservations. These are accounting limits only; they do not enforce OS resource limits or provide process isolation. See [docs/KERNEL_RESOURCE_MANAGER.md](docs/KERNEL_RESOURCE_MANAGER.md).\n\n## Kernel execution readiness

A bounded static review confirms that the current kernel provides lifecycle, persistence, capability-policy and audit foundations, but its module registry remains metadata-only. Safe module execution, OS sandbox enforcement, resource quotas, supervision and distributed execution are not established. See [docs/KERNEL_EXECUTION_GAP_AUDIT.md](docs/KERNEL_EXECUTION_GAP_AUDIT.md) for priorities and acceptance evidence. The audit did not run tests or GitHub Actions.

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

- [Organization-scoped jurisdiction governance](docs/ORGANIZATION_JURISDICTION_GOVERNANCE.md)


## META-2700 – Global resilience and continuity

The META-2700 documentation defines ten proposed modules for regional resilience, service dependencies, SLOs, incident coordination, backup governance, disaster recovery, capacity controls and operational evidence. The specifications are design documents; they do not claim implementation, testing or deployment. See [META-2700 overview](docs/META_2700_GLOBAL_RESILIENCE/README.md).


## META-2800 – Global security, trust and identity

The META-2800 documentation defines ten proposed modules for global identity, authentication, federation, authorization, cryptographic key lifecycle, secrets, privacy, consent, trust attestations and security response. These are specifications, not claims of implementation or certification. See [META-2800 overview](docs/META_2800_GLOBAL_SECURITY_TRUST_IDENTITY/README.md).


## META-2900 – Global data intelligence

Ten proposed modules for global data fabric, ingestion, quality, metadata, knowledge graph, search, analytics, interoperability, governance and explainability. Documentation only; implementation and testing are not confirmed. See [META-2900 overview](docs/META_2900_GLOBAL_DATA_INTELLIGENCE/README.md).


## Bounded kernel worker pool

The kernel includes an in-process bounded dispatcher for concurrent durable execution requests. It limits running plus queued submissions and rejects overload rather than allowing an unbounded queue. Plugin code remains delegated to an external sandbox launcher. See [Kernel Worker Pool](docs/KERNEL_WORKER_POOL.md).

## WORLD CORE X project controls

- [Master implementation map](docs/WORLD_CORE_X_MASTER_IMPLEMENTATION_MAP.md)
- [Product module acceptance matrix](docs/PRODUCT_MODULE_ACCEPTANCE_MATRIX.md)
- [Commercial launch playbook](docs/COMMERCIAL_LAUNCH_PLAYBOOK.md)
- [Release and security gates](docs/RELEASE_AND_SECURITY_GATES.md)

These documents define target behavior and release evidence. They do not mark planned features as implemented or production-ready.

## WORLD CORE X — integrated architecture package

The six consolidated engineering deliverables define one canonical architecture, logical data model, versioned API contract, security/jurisdiction controls, implementation sequence and external acceptance evidence:

- [Canonical architecture](docs/WORLD_CORE_X_CANONICAL_ARCHITECTURE.md)
- [Global data model and migration blueprint](docs/WORLD_CORE_X_GLOBAL_DATA_MODEL.md)
- [API contract blueprint](docs/WORLD_CORE_X_API_CONTRACTS.md)
- [Security and jurisdiction control matrix](docs/WORLD_CORE_X_SECURITY_JURISDICTION_MATRIX.md)
- [Implementation master plan](docs/WORLD_CORE_X_IMPLEMENTATION_MASTER_PLAN.md)
- [External acceptance package](docs/WORLD_CORE_X_EXTERNAL_ACCEPTANCE_PACKAGE.md)

These are architecture and delivery-control documents. Proposed entities and endpoints are not claims of implementation. The acceptance package is a test plan; its checks remain NOT RUN until executed in the separate test environment. See each document for scope and current limitations.

## Etapa 4 — WORLD BUSINESS OS

- [Rozsah 20 funkčních částí a implementační hranice](docs/ETAPA_04_WORLD_BUSINESS_OS.md)
- [Externí akceptační matice](docs/ETAPA_04_WORLD_BUSINESS_OS_ACCEPTANCE.md)
- [Implementační balík a aktuální omezení](docs/ETAPA_04_WORLD_BUSINESS_OS_IMPLEMENTATION.md)


## AI Orchestrator

The provider-neutral orchestrator supports bounded asynchronous local
submissions, explicit provider selection, overload rejection and lifecycle
shutdown. Streaming remains deferred. Durable transient-failure retries are
implemented in the persistent task worker with bounded backoff and
idempotency-aware at-least-once semantics. See
[docs/AI_ORCHESTRATOR.md](docs/AI_ORCHESTRATOR.md) and
[docs/AI_WORKFORCE_RELIABILITY.md](docs/AI_WORKFORCE_RELIABILITY.md).


## Global account localization

Accounts can set a language tag, ISO country preference, display currency, IANA timezone and customer entry type during registration or later in account preferences. The bundled 249-entry ISO 3166-1 reference catalogue is presented as unverified reference data; choosing a country or currency does not activate a market, enable payments, or establish legal/tax support. See [docs/GLOBAL_ACCOUNT_LOCALIZATION.md](docs/GLOBAL_ACCOUNT_LOCALIZATION.md).
