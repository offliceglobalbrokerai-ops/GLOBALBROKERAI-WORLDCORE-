# OMEGA central control plane

## Purpose

OMEGA is the supervisory control-plane entry point for WORLDCORE. It provides
one place to inspect the registered module graph and request module lifecycle
changes. The kernel remains responsible for dependency validation, persistence,
capability policy and audit events.

## API

- `GET /omega/status` — OMEGA authority, kernel health, registered modules,
  enabled counts and explicit readiness state.
- `POST /omega/modules/{module_id}/enable` — request module activation.
- `POST /omega/modules/{module_id}/disable` — request module deactivation.

OMEGA is registered as `worldcore.omega`, enabled at application startup and
persisted through the kernel store. OMEGA refuses requests when its authority
is disabled and cannot disable itself.

## Security and truthful readiness

The API is covered by the existing WORLDCORE bearer-token middleware whenever
API tokens are configured. Kernel dependency checks and lifecycle audit events
remain authoritative. OMEGA does not grant capabilities implicitly.

This integration is a supervisory control plane over declarative metadata. It
does not load or execute modules, provide operating-system process isolation,
or certify deployment security, legal compliance, scalability or production
readiness. The status endpoint therefore reports `readiness=development` and
`production_ready=false` until those properties are independently delivered
and verified.

## Next integration boundary

Each domain service must expose a typed health/readiness probe and a versioned
module contract before OMEGA can report service-level readiness. A registered
kernel module alone is not evidence that the corresponding product capability
is complete.


## Live service inventory

At application startup, the API binds references to the services it has actually
constructed: authentication, organizations and tenant access, commerce accounts,
task storage, PICO, intelligence storage/I/O, AI orchestration, jurisdiction
governance, kernel, plugin engine, package storage and sandbox supervisor.
`GET /omega/status` lists each bound service and its implementation class.
This is an initialization inventory only: it is not a deep health check and does
not prove provider connectivity, background-worker activity, external service
availability or production readiness.


The status field `module_execution_mode=declarative_metadata_only` describes
OMEGA's module lifecycle authority only. It does not mean that all WORLDCORE
features are non-executing: the separately controlled AI task worker executes
explicitly requested AI tasks through the selected provider.


## Interactive operator panel

The frontend OMEGA panel consumes the typed `GET /omega/status` inventory and
exposes enable/disable commands for registered modules through OMEGA's own
lifecycle endpoints. The OMEGA authority module is deliberately protected from
self-disable in the UI and backend. The panel also displays the initialized
service bindings and pinned external-component integration states. These
inventories remain descriptive: a bound object or enabled module is not a
substitute for a service-level health probe or production certification.


## Central Brain

- `POST /omega/brain/plan` accepts a bounded objective (1–4,000 characters).
- The deterministic planner classifies a domain, routes specialist analysis to a
  registered agent role, and returns a four-step reviewable plan.
- Potentially irreversible, externally visible, financial, or access-control
  operations are marked high risk and require human approval.
- The independent auditor role is included in every plan.
- The planner is deliberately non-executing: `execution_authorized=false`.
  It cannot call tools, mutate kernel state, access credentials, or perform
  transactions. A later execution layer must separately enforce identity,
  permissions, tenant scope, budgets, approval records, idempotency and audit.
- This is deterministic policy routing, not a claim of autonomous general
  intelligence. It is the safe initial decision layer to be extended with
  evidence-backed context and separately authorized agent adapters.
