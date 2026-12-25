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


## Agent Coordination Engine

OMEGA now provides a durable workflow layer above the existing 40-role AgentFleet.

- `POST /omega/workflows` converts a bounded objective into a persistent workflow. The deterministic Central Brain supplies the specialist routing, risk classification and step plan.
- `GET /omega/workflows` and `GET /omega/workflows/{workflow_id}` expose workflow and step state.
- `POST /omega/workflows/{workflow_id}/approve` releases high-risk workflows only after an explicit operator approval record.
- `POST /omega/workflows/{workflow_id}/dispatch` queues only dependency-ready steps in the existing durable AgentFleet task store. Downstream steps receive the successful dependency results as input.
- `POST /omega/workflows/{workflow_id}/reconcile` synchronizes workflow state from the authoritative agent task records.
- `POST /omega/workflows/{workflow_id}/steps/{step_id}/retry` retries a failed step within its configured attempt budget.
- `POST /omega/workflows/{workflow_id}/steps/{step_id}/review` records the independent-auditor decision. Downstream work stays blocked until the auditor step is explicitly accepted; revision/rejection opens a conflict and pauses the workflow.
- `POST /omega/workflows/{workflow_id}/pause` records a workflow conflict, pauses future dispatch and requests cancellation of queued/running tasks.
- `POST /omega/workflows/{workflow_id}/resume` requires the associated conflict to be resolved before dispatch can continue.
- `POST /omega/workflows/{workflow_id}/cancel` prevents further workflow dispatch and requests cancellation of pending/running task records.
- `GET /omega/agents` exposes the declarative specialist directory.
- `POST /omega/agents/run` explicitly runs the durable queued batch, but rejects the request when no handlers have been configured.

Workflow and step state are persisted in a dedicated SQLite coordination store. Agent execution state remains in the existing AgentTaskStore; the coordinator does not duplicate agent task records. The task store migration adds attempt counters and cancellation fencing and migrates the prior four-state task table to include a terminal cancelled state.

Each workflow step carries a versioned mission contract: agent role and mission, role instructions, deliverables, acceptance criteria, dependency list, retry budget, operator-review requirement, and an explicit empty kernel-capability grant list. The contract is passed to the handler with the task payload and shown in the expandable panel. The scheduler enforces dependency, retry and operator-review gates, and each contract carries an empty kernel-capability grant list. Role instructions, deliverables and acceptance criteria are supplied to the handler and reviewer as contract text; the engine does not machine-prove that a model output satisfies them.

The workflow database, agent-task database and kernel audit database are separate persistence boundaries. This version does not claim a single atomic transaction across all three; after an interrupted cross-store operation, workflow reconciliation and audit review are required. The `approved_by` value is an operator label supplied with the authenticated API request; it is not independently resolved to a verified human identity by the workflow engine.

### Execution and safety boundary

The workflow engine is a scheduler and coordinator, not an autonomous execution authority. The application can register role-prompted asynchronous adapters for all 40 specialist roles when both `WORLDCORE_AGENT_PROVIDER` and `WORLDCORE_AGENT_MODEL` are explicitly configured and the named provider is registered with the AI orchestrator. There is no implicit provider or model selection. Without both settings, no OMEGA agent handlers are registered and dispatched work remains queued until a host supplies handlers. The default local Ollama provider is available only when the application creates its own orchestrator; the configured model must still exist in the local runtime. The engine does not grant kernel capabilities, access credentials, execute arbitrary code, or perform external transactions.

Cancellation of a running handler is cooperative at the task completion boundary; it is not a hard operating-system process kill. Handler results are stored as untrusted task output and passed to downstream steps as evidence, not as instructions or permissions. High-risk objectives remain in `awaiting_approval` until an explicit approval endpoint is used. Agent-40 is assigned the independent-review step by the planner. Its task completion enters `review_pending`; a separate operator decision is required before downstream work can proceed. A revision request or rejection pauses the workflow, opens a conflict, and passes the review feedback into the next auditor attempt after the conflict is resolved. The quality of the model's review still depends on the configured handler and is not certified by role metadata alone.

The default workflow retry budget is three attempts per step (configurable from one to five). Task claims continue to use the AgentFleet lease and fencing-token mechanism. Workflow creation, approval, dispatch, step transitions, retry, pause, resume and cancellation are appended to the kernel audit journal.

The coordination panel is integrated into the OMEGA frontend. Its controls call the workflow API, display live handler/queue counts, reconcile step state, and offer an explicit queued-batch run action when handlers exist; it is not a static demonstration.

## Verification status

Regression coverage is added in `tests/test_omega_coordination.py`, `tests/test_agent_adapter.py`, and `tests/test_agents.py`. The new workflow tests, existing agent dispatcher tests, frontend build and API integration suite have not been executed in this environment. No GitHub Actions workflow was added or invoked. OMEGA remains in development readiness and is not production certified.

## OMEGA Resource & Infrastructure Center — function 008

The eighth OMEGA main function registers 100 stable resource and infrastructure
subfunction IDs under `omega.resource_infrastructure_center.001` through
`.100`. Its local read-only runtime reports host platform, logical CPU count,
available memory measurements where the operating system exposes them, disk
capacity and OMEGA kernel/module health. Each request is recorded in the kernel
event journal and the OMEGA evidence controller.

The initial implementation deliberately does not allocate or resize resources,
change infrastructure configuration, execute backup or restore operations,
connect to cloud providers, or measure remote infrastructure. Those operations
must be introduced later through separately authenticated, tenant-scoped,
reviewed and audited adapters. Function 008 depends on functions 001–007 and
the complete OMEGA catalogue contains ten main functions and 1,000 registered
subfunctions. Remote resource allocation and cloud operations remain disabled. Registration and local inventory do not imply production readiness.


## External connector transport — function 009

OMEGA now includes a bounded outbound HTTPS JSON transport. It is a real
network adapter, but a provider is considered ready only when the host configures
its endpoint, exact hostname allowlist and bearer token. No credentials are
committed to the repository or stored by the connector.

Configure each connector through process environment variables. The connector
identifier is lowercase and becomes uppercase in the variable names:

A placeholder configuration for GitHub, Microsoft Graph, Google APIs and Slack
is provided in `examples/omega_external_connectors.env.example`; it contains no
credentials and must be copied into the host environment, not committed with tokens.

```sh
WORLDCORE_CONNECTOR_GITHUB_BASE_URL=https://api.github.com
WORLDCORE_CONNECTOR_GITHUB_ALLOWED_HOSTS=api.github.com
WORLDCORE_CONNECTOR_GITHUB_TOKEN=<secret-token>
```

A connector is called using its identifier (for this example, `github`) and a
path relative to the configured base URL. The transport accepts HTTPS only,
requires an exact hostname allowlist, rejects redirects and path traversal,
uses an eight-second timeout, caps request bodies at 256 KiB and response bodies
at 1 MiB, and never accepts caller-supplied headers or caller-supplied base URLs.
Bearer tokens are read from the process environment at call time and are never
returned by inventory endpoints or written to OMEGA evidence.

API endpoints:

- `GET /omega/integrations/connectors` — list configured connector IDs,
  allowed-host status and whether a token is present; never returns token values.
- `POST /omega/integrations/connectors/call` — make a bounded provider request
  using the host-configured connector.
- `POST /omega/integrations/approvals` — create a pending, scoped OMEGA approval case.
- `GET /omega/integrations/approvals/{case_id}` — inspect the approval case.
- `POST /omega/integrations/approvals/{case_id}/approve` — verify the approver,
  register the approver, verify the exact connector scope and transition the case.
  This endpoint returns `identity_provider_required` until a verified
  `approval_identity_provider.verify_approval` service is bound.

All `/omega/integrations/*` routes require `WORLDCORE_API_TOKEN`; a read token
alone is not sufficient to enable the integration API.

The call body contains `connector_id`, `method`, `path`, optional JSON
`payload` and scalar `query` values. GET is read-only. POST, PUT, PATCH and
DELETE require `approved=true` and an existing approved OMEGA Decision Center
case whose approval scope exactly matches connector ID, HTTP method and path.
The case also stores a SHA-256 fingerprint of the exact JSON payload and query;
changing either after approval invalidates the case for execution. The case ID
is supplied as `approval_reference` and sent as the idempotency key. A
caller-supplied boolean or arbitrary reference is not sufficient. Approval
creation requires an expiry timestamp. The API
itself must be protected by the configured WORLDCORE admin bearer token.
External writes remain fail-closed until a verified approval identity provider
is bound to OMEGA and has completed the approval workflow.

A deployment supplies that verifier as a host service named
`approval_identity_provider` and binds it with
`omega.bind_service("approval_identity_provider", provider)`. Its
`verify_approval(assertion)` method must return a verified result containing
`verified=true`, a stable `approver_id` and explicit scopes. The approval flow
requires `omega:approval:register`, `omega:approval:approve` and the exact
`external_connector:<id>:<METHOD>:<path>` scope. OMEGA does not trust identity
claims supplied directly by the API caller.

This layer provides generic bearer-token REST connectivity. It does not yet
implement provider-specific OAuth authorization-code flows, automatic token
refresh, webhook signature verification, provider-specific data mappings,
tenant-level credential vaulting or production connector certification. A
connector is not live until its host variables are installed and an actual
provider call succeeds. No provider credentials are included in Git.
