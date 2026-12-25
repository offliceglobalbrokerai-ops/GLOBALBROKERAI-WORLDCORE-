# WORLD CORE X — Platform Integration Contract

**Status:** Architecture baseline / pre-implementation  
**Branch:** `architecture/worldcore-platform-contract-20261225`  
**Validation:** Documentation change only. No runtime, unit, integration, security, or frontend tests are claimed by this document.

## 1. Purpose

Define the shared integration rules for GLOBALBROKERAI — WORLD CORE X so independently developed modules can work as one platform without flattening their repositories, mixing authority boundaries, or silently depending on unfinished branches.

This contract is additive. It does not delete, rename, or declare complete any existing component.

## 2. Platform boundaries

The platform is composed of independently versioned domains:

| Domain | Responsibility | Must not own |
|---|---|---|
| OMEGA Central Brain | Platform policy coordination, governance decisions, risk evaluation, audit orchestration and bounded delegation | Arbitrary code execution, payment ledger ownership, legal interpretation as a final authority |
| AI Orchestrator | Routing and coordinating AI capabilities, specialist agents and approved model/provider adapters | OMEGA governance authority, tenant identity source of truth, payment state |
| Kernel Core | Local runtime lifecycle, capability enforcement, process/resource boundaries, durable local state where explicitly assigned | Business rules, legal data, model-provider secrets, unrestricted execution |
| Identity & Workspace | Principals, tenants, workspaces, sessions and membership | OMEGA policy decisions or module business data |
| Plugin Hub | Plugin catalogue, manifests, compatibility, installation and permission requests | Automatic trust, unrestricted plugin execution or payment settlement |
| Business modules | Their own domain workflows and records | Cross-domain database writes |
| Connectors | Explicitly scoped access to external providers | Platform-wide authority or implicit credential sharing |
| Frontend | Presentation, navigation and user interaction | Authorization decisions or direct privileged database access |

OMEGA and AI Orchestrator are peers at the platform architecture level. The AI Orchestrator may request policy evaluation from OMEGA; OMEGA may delegate an approved task to the Orchestrator. Neither is implemented as a child dependency of the other's feature branch.

## 3. Dependency direction

Allowed dependency direction:

```text
Frontend / CLI / Device clients
             |
       Versioned API contracts
             |
   Identity & Workspace boundary
             |
     Kernel capability boundary
             |
  +----------+-----------+----------------+
  |                      |                |
 OMEGA              AI Orchestrator   Domain modules
  |                      |                |
  +------ policy/task ---+--- events -----+
                         |
              Plugin & Connector adapters
                         |
                External providers
```

Rules:

1. A module depends on published interfaces, not another feature branch's internal files.
2. OMEGA and AI Orchestrator must not form a circular import or branch-ancestry dependency.
3. Domain modules own their schemas and migrations. Cross-domain access goes through APIs/events.
4. Shared contracts are versioned independently from implementations.
5. A consumer must reject an unsupported major contract version explicitly.
6. Optional providers must remain optional; the local Free Core must start without cloud services, paid APIs, or external AI providers.
7. Git submodules remain independently versioned repositories. Integration records a pinned commit and compatibility declaration; it does not copy their histories into the core repository.

## 4. Standard module manifest

Every platform module should publish a manifest with these fields:

- `module_id`: stable reverse-domain identifier.
- `display_name` and `description`.
- `module_version`: semantic version.
- `contract_versions`: supported API/event contract versions.
- `entrypoints`: declared API, CLI or UI entrypoints.
- `capabilities_requested`: least-privilege capability identifiers.
- `dependencies`: module IDs, version ranges and whether each is required or optional.
- `data_ownership`: records and schemas owned by this module.
- `lifecycle`: supported start, stop, health and recovery operations.
- `security_profile`: isolation mode and trust classification.
- `validation_profile`: required unit, contract, integration and security tests.

A manifest is descriptive metadata, not a grant of permission. Runtime authorization must be evaluated separately.

## 5. Capability and request contract

Every cross-module request must carry:

- request ID and correlation ID;
- authenticated principal and tenant/workspace scope;
- caller module ID and version;
- target module ID and contract version;
- requested operation and capability;
- creation time, expiry/deadline and idempotency key where applicable;
- validated input schema and bounded payload size.

The receiving module must independently validate identity scope, capability, contract version, input schema, deadline and idempotency. A caller-supplied tenant ID is context, not proof of authorization.

Default behavior is deny. Missing identity, invalid scope, unknown capability, expired request or unsupported contract version must fail closed.

## 6. OMEGA and AI Orchestrator interaction

### OMEGA responsibilities

- Evaluate policy and risk for privileged or cross-domain operations.
- Record decision metadata and audit references.
- Issue bounded, expiring delegations.
- Revoke or deny delegation when policy or trust state changes.
- Avoid directly executing arbitrary agent code.

### AI Orchestrator responsibilities

- Select an eligible agent/provider from an approved registry.
- Enforce task budgets, timeouts, retry limits and output constraints.
- Preserve tenant and owner scope throughout dispatch and result handling.
- Return structured outcomes and provenance to the requesting module.
- Never treat a model response as an authorization decision.

### Required interaction sequence

1. A caller submits a scoped task request.
2. Identity/workspace context is authenticated.
3. OMEGA evaluates the requested operation when policy requires it.
4. Kernel/runtime validates the capability and execution boundary.
5. AI Orchestrator dispatches only the approved bounded task.
6. The result is schema-validated and checked against the original scope.
7. The caller receives a structured result; audit metadata is retained by its owning service.

If any mandatory step fails, the operation is denied or marked failed. No fallback may silently bypass OMEGA policy or kernel authorization.

## 7. Standard lifecycle and health states

Use explicit states rather than a single ambiguous boolean:

- `DISCOVERED`: manifest found, not yet trusted.
- `VALIDATED`: manifest and compatibility checks passed.
- `REGISTERED`: module identity recorded.
- `DISABLED`: registered but unavailable for dispatch.
- `STARTING`: lifecycle startup in progress.
- `READY`: required dependencies and health checks pass.
- `DEGRADED`: module responds but a non-critical capability/dependency is unavailable.
- `FAILED`: required operation or health check failed.
- `STOPPING`: shutdown in progress.
- `STOPPED`: cleanly stopped.
- `QUARANTINED`: trust or integrity concern; dispatch prohibited.

Health responses must include state, timestamp, module version, contract versions, required dependency status and a machine-readable reason code. A degraded module must not be reported as fully healthy.

## 8. Data ownership, persistence and recovery

- Each domain owns its tables, files and migrations.
- Cross-domain transactions must use an explicit coordination pattern (outbox/inbox, idempotent commands or a documented saga); do not rely on writes into another module's database tables.
- Migrations must be additive where possible, versioned, reversible where safe, and tested against both fresh and existing databases.
- Recovery must preserve existing records and audit evidence.
- Secrets must be supplied through an explicit local secret provider or OS credential facility; never commit secrets or place them in manifests, logs or test fixtures.
- Legal datasets, payment records and user credentials remain outside the generic kernel state store.

## 9. Failure isolation and resource budgets

Every dispatched task must define or inherit bounded limits for:

- wall-clock timeout;
- CPU and memory where enforceable;
- input and output bytes;
- child-process count and lifetime where processes are used;
- retries and backoff;
- concurrency per tenant and per module;
- cancellation and cleanup behavior.

A failed subfunction must not mark unrelated subfunctions successful or failed. Batch execution must report per-item outcomes and a deterministic aggregate status. Cancellation must propagate and must not leave descendant processes or open pipes running.

## 10. Required validation gates

A module is not `READY` for integration solely because its catalogue or handlers exist.

| Gate | Minimum evidence |
|---|---|
| Static quality | Ruff/type checks or language-equivalent checks on changed files |
| Unit tests | Positive, negative, boundary and regression cases |
| Contract tests | Producer/consumer compatibility and schema rejection |
| Tenant isolation | Cross-tenant read/write/dispatch denial |
| Authorization | Deny-by-default, expiry, revocation and least privilege |
| Reliability | Timeout, cancellation, retry, idempotency and recovery |
| Persistence | Fresh DB, upgrade path, integrity and rollback/recovery |
| Frontend | Production build and API error/loading/empty states |
| Integration | Real modules connected through declared contracts |
| Release | Reproducible local evidence, dependency inventory and known limitations |

Test evidence must record commit SHA, environment, exact command, exit code and pass/fail/skip counts. Untested is a distinct state and must never be represented as passed.

## 11. Pull request and integration rules

1. Preserve every source branch and PR until its content is accounted for.
2. Do not merge a dependent PR before its declared base and contract versions are verified.
3. Rebase or recreate branches only with an explicit preservation plan; never force-push over unreviewed work.
4. Resolve shared-file collisions by assigning one canonical owner, then integrating through a reviewed change.
5. Keep OMEGA and AI Orchestrator feature lines independent.
6. Keep frontend integration separate from backend authority and security changes.
7. Exclude GitHub Actions workflows from integration unless the owner explicitly changes the no-Actions requirement.
8. Do not claim tests were run by GitHub when no such run was authorized.
9. Merge to `main` only after all mandatory gates have evidence and the integration diff is reviewed.

## 12. Current implementation status

This document establishes architecture and acceptance criteria only.

- Runtime compliance: **not yet verified**.
- Contract implementation: **not yet verified**.
- Unit/integration/security tests: **not run by this documentation change**.
- Frontend build: **not run by this documentation change**.
- Production readiness: **not established**.

The next implementation tranche should map existing OMEGA, AI Orchestrator, Kernel and Plugin Hub code to these boundaries, identify the smallest safe contract layer, and add contract tests before changing runtime behavior.
