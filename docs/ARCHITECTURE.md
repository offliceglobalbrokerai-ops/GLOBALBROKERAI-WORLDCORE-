# Architecture

## Design goals
WORLDCORE is modular, local-first, auditable, and usable without paid cloud services.

## Initial service
The first API is a small FastAPI application. Its health endpoint has no database, network, model, or credential dependency.

## Intended boundaries
- **Kernel:** persistent module registry, dependency-aware lifecycle, deny-by-default capabilities, event bus and local kernel management API.
- **Orchestrator:** provider-neutral task routing.
- **Plugins:** declarative manifests, explicit lifecycle controls and deny-by-default permission grants. Current plugin registration stores metadata only; it does not execute plugin code.
- **Persistence:** repository interfaces with SQLite default and optional PostgreSQL.
- **IDE:** React + TypeScript client.
- **PICO:** analytics and intelligence services.
- **Installer:** reproducible local setup, including Termux.

## Cost and privacy rules
1. Local execution is the default.
2. Remote providers are disabled unless explicitly configured.
3. No silent fallback to a paid API.
4. Secrets are supplied through environment variables and never committed.
5. Plugins declare permissions before activation.
6. Network access is opt-in and documented.

## Plugin execution safety
The initial Plugin Engine validates and catalogs declarative manifests, supports register/enable/disable operations, and grants only permissions declared by a manifest after an explicit API request. It does not import, install, or execute third-party code. The capability policy is an application-level control, not an operating-system sandbox. The guarded `worldcore-serve` command binds to loopback by default. A non-loopback bind requires `WORLDCORE_API_TOKEN` with at least 32 characters. When configured, bearer authentication protects every route except `/health` using constant-time token comparison. `WORLDCORE_API_TOKEN` is the administrator credential; `WORLDCORE_READ_TOKEN` is restricted to safe read methods and cannot mutate state.

## Current limitation
The IDE, background task worker, durable plugin storage, plugin package installation, process isolation, production deployment remains unimplemented.


## Kernel runtime

The kernel is a local service composed of a dependency-aware module registry,
a deny-by-default capability policy, a synchronous event bus and a SQLite
metadata store. Module metadata, lifecycle state, declared dependencies and
explicit capability grants survive process restarts. Dependencies must be
registered before dependents and enabled before dependents can be enabled.
An enabled dependency cannot be disabled while an enabled dependent uses it.

Management endpoints:
- `GET /kernel/status`
- `GET /kernel/modules`, `POST /kernel/modules`
- `POST /kernel/modules/{module_id}/enable`
- `POST /kernel/modules/{module_id}/disable`
- `DELETE /kernel/modules/{module_id}` (disabled modules without dependents only)
- `GET /kernel/events` (durable lifecycle event journal)
- `GET /kernel/capabilities`
- `POST /kernel/modules/{module_id}/capabilities/grant`
- `POST /kernel/modules/{module_id}/capabilities/revoke`

The event bus supports subscription removal and dispatches against a stable
snapshot. Handler exceptions propagate to the publisher. Kernel persistence
stores declarative metadata only. It does not execute modules, isolate
processes, or provide OS-level enforcement. The management API supports optional bearer-token authentication. The supported server launcher refuses non-loopback binding without a strong token. Direct invocation of Uvicorn bypasses that bind guard and is not the supported remote deployment path.


## Kernel operations

The kernel exposes read-only local diagnostics at `GET /kernel/health`, including SQLite quick-check, module dependency consistency, orphaned capability grants and execution mode. Small non-secret JSON operational settings can be managed through `GET /kernel/config`, `PUT /kernel/config/{key}` and `DELETE /kernel/config/{key}`. Configuration rejects secret-like keys/fields and credential-shaped strings; it is not a secrets manager. Plugin code remains inert unless an operator explicitly configures and reviews an external launcher. WORLDCORE includes an opt-in Linux bubblewrap launcher (`worldcore.plugins.linux_sandbox_launcher`) that creates isolated user/PID/network/IPC/UTS/cgroup namespaces, read-only runtime and package mounts, a private temporary directory, and a capability-free child environment. It now requires a protected, operator-reviewed seccomp-BPF policy passed to bubblewrap through an inherited file descriptor, and fails closed if that policy is absent or invalid. Cgroup v2 can enforce configured CPU, memory and PID ceilings under a delegated hierarchy. These controls are not production-certified; real-host adversarial verification and independent review remain mandatory. See `docs/LINUX_SANDBOX.md`.


## Kernel audit integrity

Every durable kernel event is also written to a sequential SHA-256 hash-linked audit journal in the same SQLite transaction. `GET /kernel/audit` returns recent entries and `GET /kernel/audit/integrity` verifies the complete chain. This is tamper-evident for accidental or unauthorized row edits, not cryptographic proof against an attacker who can rewrite the database and recompute the chain; production deployments still need protected backups and external log retention.

## Tenant plugin runtime authorization

`TenantPluginRuntimePolicy` is a fail-closed gate for the point immediately
before a tenant plugin is delegated to the configured external process
supervisor. It checks the organization-specific declaration, declared
permission, explicit organization grant, exact installed version and package
health. It refuses execution if no launcher is configured and passes the
tenant identifier in the process protocol.

The gate and opt-in supervisor are constructed in application state, but no
public plugin invocation endpoint is exposed yet. The built-in Linux launcher
uses bubblewrap for namespace, filesystem, network and capability isolation;
it does not yet install a seccomp syscall allowlist. Hard CPU/memory/PID
limits require explicitly configured cgroup v2 integration. Do not treat
application-level grants as OS isolation or this implementation as a completed
production security certification.


## Kernel execution gateway

`KernelExecutionGateway` is an explicit library boundary for a future plugin invocation path. It requires an enabled kernel module with an explicit capability grant, requires explicit per-module resource accounting limits, validates payloads as finite JSON, and delegates only to `PluginProcessSupervisor`. Reservations are released in a `finally` block. The gateway is not exposed as a public API route. The configured launcher is responsible for OS isolation; the built-in Linux option uses bubblewrap and is documented in `docs/LINUX_SANDBOX.md`. Application quotas are accounting only, while hard CPU/memory/PID enforcement requires explicitly configured cgroup v2 integration.
