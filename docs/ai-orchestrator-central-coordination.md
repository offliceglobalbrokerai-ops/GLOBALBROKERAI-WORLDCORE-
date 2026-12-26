# AI Orchestrator — 001. Central AI Coordination

This document describes the implementation contract for the first of the 16 AI
Orchestrator main functions. It does not redefine or merge the other 15 main
functions.

## Registry

- Main function: `001. AI Orchestrator – Central AI Coordination`
- Stable subfunction IDs: `001.001` through `001.500`
- 10 groups, 50 subfunctions per group
- Every catalog entry has a unique name, description, capability key and
  capability action.
- Every capability key is bound to a distinct executable Python handler.
- Handlers share typed persistence and service primitives; the registry does
  not claim 500 separate AI models or 500 independently authored algorithms.

| ID range | Group | Responsibility |
|---|---|---|
| 001.001–001.050 | Central AI Control | Runtime, control plane, registry, policy and state |
| 001.051–001.100 | AI Systems Coordination | Providers, models, routing, capacity and service health |
| 001.101–001.150 | Request Management | Intake, schema, normalization, policy and privacy |
| 001.151–001.200 | Process Coordination | Dispatch, workers, leases, failure and recovery |
| 001.201–001.250 | Model Collaboration Control | Comparison, shared context, consensus and output quality |
| 001.251–001.300 | AI Agent Coordination | Registry, roles, assignment, handoff and governance |
| 001.301–001.350 | Central Task Distribution | Task intake, queue, delivery and persistence |
| 001.351–001.400 | Priority & Dependency Control | Priority, dependency graph, readiness and scheduling |
| 001.401–001.450 | Workflow Coordination | Workflow definition, approval, orchestration and lifecycle |
| 001.451–001.500 | Central Oversight & Control | Metrics, health, evidence, audit and governance |

## Runtime operations

The runtime supports two levels:

1. Direct service actions such as provider listing/generation, task creation and
   inspection, priority/dependency updates, agent inventory, workflow lifecycle
   operations, monitoring and audit checks.
2. `action: "run"`, which executes the catalog-specific capability action for
   the requested subfunction ID. Each ID is resolved to its own bound handler.

Capability state is stored in SQLite by `tenant_id + capability_key`, with
revision checks for state reconciliation. Capability change history is
append-only. Task state and workflow state use the existing WORLDCORE and OMEGA
stores.

### Authenticated API

- `GET /ai/orchestrator/subfunctions` — list all 500 definitions.
- `GET /ai/orchestrator/subfunctions/status` — registry, handler and service status.
- `GET /ai/orchestrator/evidence?limit=100` — caller's evidence history and
  ledger integrity.
- `POST /ai/orchestrator/subfunctions/{subfunction_id}/execute` — synchronous
  execution.
- `POST /ai/orchestrator/subfunctions/{subfunction_id}/execute-async` — explicit
  agent dispatch for IDs 001.251–001.300 and workflow dispatch for IDs
  001.401–001.450.

Example request:

```json
{
  "action": "run",
  "payload": {
    "provider": "ollama",
    "model": "local-model",
    "prompt": "Summarize this input"
  }
}
```

The API derives tenant identity from the authenticated account and overwrites
any caller-supplied `tenant_id`. Execution also requires the kernel
`ai.execute` capability. Workflow mutations verify ownership before changing
state. Provider routing is explicit; there is no implicit provider fallback.

Agent assignment uses `action: "run"` on the Assignment Planning capability.
It creates a durable task owned by the authenticated tenant. Agent task listing,
status, cancellation and retry are tenant-filtered. Dispatch runs one queued
agent task for that tenant through the asynchronous endpoint:

```json
{
  "action": "dispatch",
  "payload": {}
}
```

Workflow dispatch also uses the asynchronous endpoint:

```json
{
  "action": "dispatch",
  "payload": {
    "workflow_id": "workflow-id"
  }
}
```

## Additional executable action contracts

The capability runtime also implements explicit contracts for provider inventory,
availability and lifecycle inspection; request authorization and outcome recording;
parallel model evaluation; evidence alignment; explicit decision recording; agent
availability and workload inspection; task queue and workload summaries; priority
evaluation, inspection, update recording and policy reconciliation; and monitoring
status, anomaly, readiness and oversight reports.

These operations use registered local providers, tenant-scoped task/evidence
records, or revisioned SQLite capability state. Operations that need external
runtime services report the service as unavailable rather than fabricating a
successful dispatch. A priority update is currently recorded as a capability
decision and does not mutate the underlying task priority.

## Evidence and recovery

- Each execution writes `started`, then `succeeded` or `failed`.
- Result data is represented by a SHA-256 digest; exception details are limited
  to the exception type.
- The evidence ledger is tenant-filtered for retrieval and globally verified
  through a SHA-256 hash chain.
- Evidence rows and capability change-history rows reject updates and deletes.
- Existing two-state evidence tables are migrated to support the three-state
  lifecycle without rewriting existing event contents.
- Task heartbeat renewal, stale lease recovery and failed-task retry can be
  scoped to a tenant.
- Failed tasks can only be retried after dependency checks pass.
- Provider failure isolation is persisted per tenant and enforced by route
  selection and direct generation.

## Local verification gate

Before merge, run the focused tests and then the full repository suite in a
supported local Python environment:

```bash
python -m pytest tests/test_ai_central_coordination.py
python -m pytest
```

Also review API authentication, SQLite migration behavior, workflow ownership,
task lease fencing, evidence integrity and provider routing. No GitHub Actions
workflow is required or enabled by this implementation.

The current PR contains regression tests but they have not been executed.
Production readiness must not be inferred from registry size or passing
catalog-construction checks alone.
