# Kernel Runtime X — interactive control surface

## Purpose

The Kernel Runtime X panel is the operator-facing control surface for the existing local Kernel API. It is not a simulation: each enabled control calls the corresponding HTTP endpoint and refreshes the displayed state after the operation.

## Available interactive controls

- Refresh runtime status, health checks, Self-Doctor findings, audit integrity, audit entries, events, modules, grants, and stored configuration.
- Re-run the read-only Self-Doctor diagnosis.
- Register a module with a version and declared dependencies.
- Enable or disable a registered module, subject to registry dependency rules.
- Unregister a disabled module, subject to registry and plugin-manifest constraints. The UI asks for confirmation.
- Grant and revoke module-wide capabilities.
- Store and delete non-secret kernel configuration values. Values are parsed as JSON by the UI and remain subject to the backend secret-like-value rejection rules.
- View worker-pool capacity, sandbox availability, and startup recovery configuration.

## Safety boundaries

- Module registration stores metadata only; it does not install or execute module code.
- Enabling a module changes its lifecycle state; it does not prove that an external implementation is installed or healthy.
- Module-wide grants are not tenant-scoped grants and must not be used as authorization for tenant plugin execution.
- Plugin execution remains fail-closed unless an independently reviewed external sandbox is configured, tenant-scoped authorization succeeds, and the required security audit is available.
- Configuration controls cannot store credentials or secret-like values.
- Self-Doctor remains read-only. No automatic repair is exposed.
- The health endpoint is a point-in-time snapshot. It is not continuous CPU, memory, disk, process, or latency telemetry.

## Implemented elsewhere in the backend but not exposed as direct panel actions

- Tenant-scoped capability grant, revoke, and authorization checks.
- Durable execution preparation, worker dispatch, cancellation, leases, and interrupted-execution recovery.
- Resource reservation/accounting APIs.
- Event subscription lifecycle and event publication.
- Lower-level execution gateway and external sandbox process supervision.

These require dedicated operator workflows and additional authorization/context fields before being exposed in the customer panel. In particular, execution must not be exposed as an unrestricted "run arbitrary code" button.

## Remaining runtime engineering gaps

- Continuous host CPU, memory, storage, process, and latency telemetry with bounded history.
- OS-enforced CPU/memory/network/filesystem/process isolation attested by platform probes.
- Runtime component supervisor with health-aware restart policy and operator-approved recovery.
- Scheduler policies, priorities, fairness, and durable queue inspection/cancellation in the panel.
- Tenant-scoped governance UI with authenticated principal context.
- Runtime lifecycle shutdown/close orchestration and startup/upgrade compatibility checks.
- Frontend component tests and a reproducible TypeScript production build in the target environment.

## Verification status

The frontend API wrappers and panel controls have been committed to the working branch. Existing backend routes are reused. No TypeScript build, browser interaction test, Python test suite, or target-device installation was run as part of this change. The panel must therefore be treated as implemented in source but not yet build-verified or runtime-verified.
