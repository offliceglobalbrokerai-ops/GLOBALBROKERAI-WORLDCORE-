# WORLDCORE implementation roadmap

Percentages below are engineering estimates from the code currently present in the repository. They are not test-pass rates, production-readiness claims, or proof of deployment.

## Current progress

| Area | Estimated implementation | Evidence / remaining work |
|---|---:|---|
| Free Core protection | 88% | Permanent Free catalogue, server-side Premium allowlist, per-feature grant state, explicit planned implementation status, IDE display and regression tests committed; feature-by-feature service gates and billing integration remain. |
| Repository foundation and architecture | 85% | FastAPI package, metadata, CI definition and architecture docs exist; GitHub Actions run 211 passed the configured CI jobs, including backend checks and frontend production build. |
| WORLDCORE Kernel | 99% | Persistent lifecycle, dependency checks, strict capability identifiers, runtime authorization gates, SQLite integrity diagnostics, validated non-secret config manager, hash-linked audit journal, plugin manifests, safe removal, bearer-token middleware and guarded launcher; external OS sandbox enforcement and independent security review remain. |
| AI Orchestrator | 68% | Provider contract, explicit routing, Ollama adapter, atomic task claims, reusable worker, synchronous API execution and local worker CLI exist; crash leases, cancellation, streaming, retries and live Ollama tests remain. |
| Database and API | 70% | SQLite task persistence, additive schema upgrade, atomic queue claims, strict task lifecycle, guarded server launcher and optional bearer authentication exist; formal migrations, fine-grained authorization and optional PostgreSQL remain. |
| Plugin Engine | 60% | Manifest validation, lifecycle API, local ZIP builder/installer, SHA-256 integrity checks, dependency checks, atomic metadata store, audit log, lockfile, CLI, persistent kernel integration and explicit runtime permission gate exist; signed publishers, safe upgrades and sandbox remain. |
| WORLDCORE IDE | 35% | React/TypeScript Vite dashboard, typed API client, task execution panel, runtime status, module/plugin views and PICO metric explorer exist; frontend production build passes CI; editor/terminal, authentication and end-to-end testing remain. |
| PICO Intelligence | 70% | Deterministic descriptive analytics, provenance tracking, SQLite observation persistence, bounded history API, tenant-scoped organization ingestion/history/catalogue/deletion and tenant isolation tests are committed; streaming ingestion, retention, alerting and visualization remain. |
| Termux installer and packaging | 20% | Safe local installer, isolated Python environment and loopback launcher exist; Android device validation, background service, backups and APK packaging remain. |
| Intelligence services (7 domains) | 68% | SQLite data core, tenant-scoped records/graph/discovery/matching, organization-namespaced metadata agents, approval queues, event history and consent-gated tenant CSV import/export are implemented; live connectors, semantic ranking, agent execution sandbox and production review remain. |
| Deployment and operations | 0% | No production deployment, monitoring or backup workflow verified. |

**Overall project estimate: approximately 47%.** This is a rough weighted planning estimate across the platform, not a measured completion metric. UI, installer, plugin engine and production operations are still missing.

## Milestone 0 — repository foundation
- [x] Establish project metadata and minimal FastAPI application
- [x] Add health endpoint and automated test
- [x] Add CI workflow and architecture notes
- [ ] Verify CI on GitHub

## Milestone 1 — kernel
- [x] Define module lifecycle and configuration contracts
- [x] Add persistent kernel metadata store, plugin manifest restoration and lifecycle API
- [x] Add durable structured lifecycle event journal and safe module removal
- [x] Add dependency-aware module lifecycle and event subscription management
- [x] Add guarded API server entry point and authentication regression tests
- [ ] Add structured audit logging and error model
- [x] Add capability policy with explicit permissions
- [x] Enforce enabled-state and explicit grants at runtime; persist authorization and denial audit events
- [x] Add kernel unit tests
- [x] Verify kernel runtime and API regression tests in CI

## Milestone 2 — persistence and API
- [x] Implement local SQLite task storage
- [x] Add task create, list and read endpoints
- [ ] Add schema migrations
- [x] Add bearer-token authentication and reject remote binds without a strong token in the supported server launcher
- [ ] Add fine-grained role-based authorization
- [ ] Add optional PostgreSQL adapter
- [x] Add synchronous task execution and lifecycle transitions
- [x] Add atomic task claims and explicit local worker
- [ ] Add crash-recovery leases and durable retry policy

## Milestone 3 — AI orchestration
- [x] Define provider-neutral model interface
- [x] Add optional Ollama adapter
- [x] Require explicit provider selection
- [x] Prohibit silent paid-provider fallback
- [x] Connect task execution to explicitly selected provider
- [x] Require enabled built-in runtime module and persisted `ai.execute` capability before API task execution
- [x] Add opt-in worker CLI without implicit background startup
- [ ] Add background queue, cancellation and streaming
- [ ] Add end-to-end tests against a local Ollama instance

## Milestone 4 — plugin engine
- [x] Define plugin manifest and version contract
- [x] Add permission declarations and deny-by-default grants
- [x] Add opt-in external process supervisor contract, safe argv launch, entrypoint containment, timeout and protocol tests
- [ ] Integrate a reviewed OS sandbox wrapper with network/filesystem/syscall/resource restrictions
- [x] Add metadata registration, enable and disable operations
- [x] Add local package build, install, uninstall and health operations
- [x] Add package integrity checks, dependency validation, audit log and CLI
- [x] Add plugin runtime permission enforcement gate
- [ ] Add signed publisher identities and safe upgrades
- [ ] Integrate and independently validate OS-level plugin sandbox

## Milestone 5 — WORLDCORE IDE
- [x] Establish React + TypeScript + Vite application
- [x] Add typed API client for health, tasks, providers, kernel and plugins
- [x] Add task creation and explicit execution dashboard
- [x] Add local Vite proxy and environment-based API URL
- [x] Verify frontend production build in CI
- [ ] Add editor/terminal and authenticated API workflow

## Milestone 6 — PICO intelligence
- [x] Add deterministic descriptive analytics interface
- [x] Preserve source provenance and explain each summary
- [x] Test deterministic behavior and invalid observations
- [x] Add durable SQLite observation ingestion and chronological metric history API
- [x] Add metric catalogue with observation counts, time bounds and source counts
- [x] Add metric-history deletion and API regression coverage
- [x] Add persisted metric summary endpoint
- [x] Add WORLDCORE IDE metric catalogue, history sparkline, summary statistics and history deletion
- [ ] Add streaming ingestion, retention policies and alert rules

## Milestone 7 — Termux and packaging
- [x] Add safe Termux setup and local launcher scripts
- [x] Detect Termux environment and install Python/Git dependencies
- [x] Use isolated virtual environment and loopback-only API binding
- [x] Never install paid services or enable remote services without consent
- [ ] Validate on a real Android/Termux device
- [ ] Add backup, service supervision and APK packaging

A milestone is complete only after implementation, tests, and documentation are verified. Local SQLite is the default; no paid API or hosted runtime is required.


## Milestone 8 — global intelligence services
- [x] Add provenance-aware structured records for core business entities
- [x] Add typed knowledge graph relationships
- [x] Add bounded local discovery search
- [x] Add explainable deterministic tag-overlap matching
- [x] Add metadata-only AI agent registry with disabled-by-default state
- [x] Add durable approval queue with one-way decisions and attribution
- [x] Add persistent global monitoring event journal
- [x] Add API regression tests and initial IDE control panel
- [ ] Add consent-based source connectors, semantic ranking, tenant isolation and sandboxed agent execution


## Milestone 9 — consent-gated data exchange
- [x] Add bounded local CSV ingestion (1 MB / 1,000 rows) with strict schema validation
- [x] Require explicit confirmation of the right to import data
- [x] Persist source registry and import history with record provenance
- [x] Add CSV export endpoint and WORLDCORE IDE import/export workflow
- [ ] Add reviewed live-source adapters, provider terms review, rate limits and incremental synchronization
- [x] Make CSV imports atomic and idempotent per source, with duplicate reporting
- [ ] Add cross-source entity resolution, reviewed merge/conflict workflows and large-import background jobs


## Milestone 10 — modular entitlements and monetization
- [x] Define permanent Free Core and separately identifiable Premium capabilities
- [x] Add administrator-controlled Premium allowlist from backend environment configuration
- [x] Ignore unknown Premium identifiers and deny Premium by default
- [x] Expose per-feature activation state through the entitlements API
- [x] Connect the IDE catalogue to server-reported entitlement state
- [x] Document package strategy and commercial launch requirements
- [ ] Enforce entitlements at every corresponding Premium service operation
- [ ] Add customer identity, verified payment events and durable licence ledger
- [ ] Add subscription lifecycle, usage metering and billing reconciliation


### Milestone 10.1 — grant/readiness separation and operator configuration
- [x] Add human-readable Premium feature names and descriptions
- [x] Expose grant_enabled separately from implementation_status
- [x] Mark unimplemented Premium catalogue entries as planned
- [x] Update IDE to show grant state without claiming service activation
- [x] Add regression coverage for grant/readiness separation
- [x] Document safe entitlement lifecycle and deployment configuration
- [ ] Add route-level Premium enforcement as each Premium service is implemented


## Milestone 11 — organization and account foundations

- [x] Add local SQLite organization registry
- [x] Assign the creator the initial owner role transactionally
- [x] Add membership listing, role updates and removal
- [x] Prevent removal or demotion of the last organization owner
- [x] Add persistence and role-invariant regression tests
- [x] Document the current security boundary and unimplemented tenant isolation
- [ ] Connect memberships to authenticated identities
- [ ] Add authorization checks and tenant-scoped access to existing API data
- [ ] Add invitation workflow, audit history and organization-scoped migrations


## Milestone 12 — account identity and authentication

- [x] Add SQLite account, session and one-time-token persistence
- [x] Add salted PBKDF2 password hashing and password validation
- [x] Add account registration, login, profile and logout service
- [x] Add session expiry, revocation and password-reset session invalidation
- [x] Add single-use email-verification and password-reset token services
- [x] Add account HTTP routes with end-user bearer-session checks
- [x] Add process-local registration/login throttling
- [x] Add service, API and rate-limit regression tests
- [x] Document the email-delivery and production-security boundaries
- [ ] Configure trusted email delivery and public recovery workflows
- [ ] Add distributed rate limiting, MFA and account lockout
- [ ] Connect authenticated identities to organization memberships and tenant-scoped data access


### Milestone 13 — authenticated organization access
- [x] Connect account identities to organization creation and membership lookup
- [x] Add role-checked member listing, invitations, acceptance and role changes
- [x] Bind invitations to normalized account email and expiring single-use tokens
- [x] Add organization membership audit events
- [ ] Deliver invitations through a verified email provider
- [ ] Apply tenant-scoped authorization to tasks, intelligence, PICO and files
- [ ] Add ownership transfer workflow and retention controls


### Milestone 14 — tenant isolation foundation
- [x] Add deny-by-default tenant context resolution from authenticated organization membership
- [x] Add additive tenant_id migration for task records
- [x] Add organization-scoped task create, list, detail and execution endpoints
- [x] Keep legacy records unassigned instead of guessing customer ownership
- [ ] Scope PICO observations and Intelligence records/imports/links by tenant
- [ ] Scope plugin data, exports, files and backup/restore workflows
- [ ] Retire or protect legacy unscoped public routes before multi-customer deployment
- [ ] Run cross-tenant authorization tests in a separately approved validation step


### Milestone 15 — tenant-scoped PICO and Intelligence core
- [x] Add additive tenant_id migrations for PICO observations, Intelligence records and graph links
- [x] Add organization-scoped PICO ingestion, catalogue, history and deletion routes
- [x] Add organization-scoped Intelligence record and graph-link routes
- [x] Reject graph edges that cross organization boundaries
- [ ] Scope CSV import/export, discovery, matching, approvals, agent metadata and event history
- [ ] Protect or retire legacy global data routes before public multi-tenant deployment


### Milestone 16 — Intelligence tenant coverage
- [x] Scope deterministic discovery and tag matching to organization-owned records
- [x] Namespace metadata-only agent registry by organization
- [x] Scope approval queues and enforce authenticated decision attribution
- [x] Scope monitoring events and event history
- [x] Scope CSV imports, source/import history and CSV exports
- [x] Keep tenant-owned records out of legacy global read paths
- [ ] Complete plugin package/grant tenant ownership and storage isolation
- [ ] Add end-to-end account and organization authorization coverage
- [ ] Review legacy global write endpoints before public deployment


### Milestone 17 — organization plugin catalogue and grants
- [x] Add per-organization plugin metadata registry with composite tenant/plugin identity
- [x] Enforce declared-capability-only grants and scoped revocation
- [x] Record organization-scoped plugin audit events
- [x] Add authenticated organization plugin catalogue and administration routes
- [x] Add tenant isolation tests for duplicate plugin identifiers and grants
- [ ] Design tenant-aware package storage and reviewed runtime integration
- [ ] Bind tenant grants to a safe execution sandbox; metadata grants are not runtime grants


### Milestone 18 — tenant package storage
- [x] Add per-organization package storage roots derived from organization IDs
- [x] Enforce package size, archive safety and SHA-256 integrity checks
- [x] Require exact agreement with the organization's plugin declaration
- [x] Add tenant-scoped package inventory, health and uninstall operations
- [x] Add authenticated organization package API routes and isolation tests
- [ ] Add OS-enforced per-plugin sandbox, quotas, publisher signatures and security review


### Milestone 19 — kernel operations and diagnostics
- [x] Add validated persistent non-secret kernel configuration
- [x] Add read-only SQLite integrity and module dependency diagnostics
- [x] Add capability identifier validation and bounded input rules
- [x] Expose kernel health and configuration API endpoints
- [x] Document the distinction between application permissions and OS sandboxing
- [ ] Integrate and independently verify an OS-enforced plugin sandbox
- [ ] Perform independent security review and full regression run


### Milestone 20 — tamper-evident kernel audit
- [x] Write every durable kernel event and its audit entry in one SQLite transaction
- [x] Chain entries with SHA-256 previous-entry hashes
- [x] Add full-chain verification and recent audit API
- [x] Include audit integrity in kernel health diagnostics
- [ ] Protect audit exports/backups outside the local database trust boundary

### Kernel Security 2.0 — tenant runtime gate (implementation stage)
- [x] Add a fail-closed tenant runtime authorization gate.
- [x] Require organization declaration, declared permission and explicit tenant grant before execution.
- [x] Require the exact plugin version to be installed for that organization.
- [x] Require a healthy installed package before execution.
- [x] Refuse execution when no operator-configured external sandbox launcher is present.
- [x] Pass tenant context explicitly to the external process protocol.
- [x] Wire the fail-closed policy and opt-in supervisor into application state without exposing a public execution route.
- [x] Add focused regression tests for cross-tenant denial, grants, package version, and fail-closed behavior.
- [ ] Integrate the gate into a production plugin invocation API after independent review of the external sandbox launcher.
- [ ] Validate an actual OS sandbox profile (filesystem, network, syscall and resource limits) on supported deployment targets.
- [ ] Run the test suite and independent security review before production claims.

This milestone implements an authorization gate, not an OS sandbox. The existing external launcher remains operator-supplied and must be independently reviewed. Tests are committed but have not been run in this no-Actions workflow.


### Milestone 21 — AI PERSONAL X account and API integration (22 December 2026)

- [x] Connect Personal X provider catalogue to authenticated account API.
- [x] Persist provider scopes per account in local SQLite; never store provider tokens in the consent table.
- [x] Validate every requested scope against the selected provider manifest.
- [x] Add account-scoped grant, list and revoke endpoints.
- [x] Add deterministic assistant request planning against the authenticated account's granted scopes.
- [x] Keep provider execution disabled; client payloads cannot assert trusted confirmation.
- [x] Add WORLD CORE homepage sign-in/registration, provider consent controls and plan preview.
- [x] Add focused storage and API regression tests.
- [ ] Execute the new backend tests and Ruff checks locally.
- [ ] Execute the frontend TypeScript production build.
- [ ] Implement reviewed OAuth callbacks, encrypted provider-token storage and provider-specific adapters.
- [ ] Implement trusted confirmation records and idempotent execution before any sensitive side effect.
- [ ] Validate native Android/Windows voice, screen and app-control adapters on supported devices.

The completed items above are implementation commits, not a test-pass or production-readiness claim.


### Milestone 22 — AI CORE ONE local compute fabric (integration stage)

- [x] Port the 32×32 logical-slot scheduler as a separate opt-in component; logical slots are not physical CPU/GPU cores.
- [x] Bound local worker count, global in-flight work and per-node capacity.
- [x] Detect a conservative device profile from physical/container memory and CPU count.
- [x] Require explicitly registered capability handlers; reject unregistered task types.
- [x] Support virtual-node lifecycle, cancellation and immutable task receipts.
- [x] Add adaptive batching with ordered result collection and conservative CPU batch sizing.
- [x] Add opt-in per-task CPU/memory reservation accounting through the kernel ResourceManager, with release on completion and fail-closed quota denial.
- [x] Add focused tests for resource limits, capability denial, scheduling, cancellation and batch ordering.
- [x] Connect the component to an application-owned lifecycle with conservative local quotas and a FastAPI shutdown hook; no task handlers are registered automatically.
- [ ] Port and review the authenticated remote-worker protocol, registry and worker agent separately; no remote worker is enabled by this milestone.
- [ ] Run focused tests and Ruff locally; no GitHub Actions are used.

This milestone adds importable local compute components. It does not create physical cores, start background services, execute arbitrary payload code, connect remote hosts, or replace the existing AIOrchestrator scheduler.
