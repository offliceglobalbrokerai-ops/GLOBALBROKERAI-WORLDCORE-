# WORLD CORE Kernel — Enterprise Product Roadmap

## Purpose
Turn the existing WORLDCORE kernel into a separately installable and licensable
developer product. This roadmap is a plan; an item is not complete until code,
automated tests, documentation, and CI evidence exist.

## Existing foundation observed in the repository
- Declarative module registration and dependency-aware lifecycle states.
- Deny-by-default application capability grants.
- In-process synchronous event bus.
- SQLite persistence for module state, grants, plugin manifests, and event journal.
- Restoration of persisted module and grant state.

The current capability policy is application-level authorization, not an operating
system security boundary. The registry is metadata-only and does not import or
execute plugin code.

## Added in this branch: controlled Plugin Runtime
- Accepts an explicitly supplied trusted Python module object.
- Requires the module to be registered, enabled, and version-matched.
- Requires the explicit runtime.start capability.
- Provides start, stop, stop-all, and runtime-state inspection.
- Does not import packages or execute plugin archives.
- Does not claim process or OS isolation.

## Enterprise workstreams

| Workstream | Scope | Acceptance evidence |
|---|---|---|
| Runtime hardening | Startup/shutdown contracts, concurrency, timeouts, failure recovery | Unit, integration, stress tests |
| Security sandbox | Separate worker process/container, least privilege, filesystem/network policy, resource limits | Threat model, security tests, independent review |
| Distributed core | Message transport, idempotency, retries, leases, health and recovery | Multi-process integration and failure-injection tests |
| Developer SDK | Stable public interfaces, module templates, typed API, compatibility policy | Installable package and end-to-end sample |
| API integration | Authenticated module administration and runtime endpoints | API contract and authorization tests |
| Monitoring | Structured logs, metrics, health/readiness, audit export | Observable demo and operational runbook |
| Installer and packaging | Reproducible package, upgrade/rollback, configuration validation | Clean-machine install and upgrade tests |
| Enterprise operations | Backup/restore, migrations, support policy, license enforcement | Recovery drill and release checklist |

## Delivery order
1. Controlled runtime foundation.
2. Runtime lifecycle and failure tests.
3. Isolated worker process; never treat in-process Python plugins as sandboxed.
4. Stable SDK and example modules.
5. Authenticated API and administrative controls.
6. Distributed transport and operational monitoring.
7. Installer, versioned migrations, release automation, and customer documentation.
8. Security review, compatibility matrix, and commercial licensing package.

## Commercial readiness gates
Do not market the product as enterprise-safe or sandboxed until the isolation
boundary has been implemented and independently reviewed. Do not claim performance
or cost savings without reproducible benchmarks. Confirm ownership and all
third-party dependency licenses before commercial distribution.
