# WORLDCORE AI Workflow Executor

Status: implementation present on `worldcore-development`; tests have been added but not executed in this environment.

## Scope

`worldcore.ai.workflow_executor.AIWorkflowExecutor` connects tenant-scoped `WorkflowStore` runs to the shared `AIOrchestrator`. The authenticated API exposes a bounded AI-only step operation:

`POST /organizations/{organization_id}/workflow-runs/{run_id}/steps/{step_key}/run-ai`

The caller must be an active organization member. The authenticated user ID is the worker principal; an organization administrator must grant that exact principal the required AI capability. The provider must already be explicitly registered in the app.

## Supported capabilities

- `ai.generate`
- `ai.analyze`
- `ai.summarize`

Other capabilities are rejected before the step is claimed. This executor does not invoke business actions.

## Execution controls

- Tenant-scoped run and step lookup.
- Workflow engine enforces worker capability grants, sequential ordering, approval state, retry/backoff, leases, attempts and version fencing.
- The model prompt treats workflow input as untrusted data and instructs the model not to claim external side effects.
- Provider and model are explicit request fields; no implicit fallback is used.
- Generated output is size-limited and records provider/model/adapter metadata.
- Kernel AI runtime capability is checked before execution.
- Approval-required steps remain blocked until an authorized human approves; requester cannot approve their own run.

## Boundaries

No arbitrary Python, shell, SQL, plugin invocation, payment, email, supplier activation, external change, or legal submission is executed. Consequential actions require separate provider-specific adapters with authorization, idempotency, reconciliation, cancellation and audit controls.

## Known limitations

- The workflow executor uses a bounded lease and does not yet renew it during a long model call. Current model request timeout is bounded to 600 seconds while workflow leases are at most 900 seconds; adapter-specific timeout enforcement remains necessary.
- Workflow runs are not automatically polled by `worldcore-worker`; the AI step API is explicitly invoked. The task worker and workflow executor are separate execution paths.
- The workflow engine is SQLite-backed; this is not a distributed multi-host scheduler.
- Exactly-once execution against remote model providers cannot be guaranteed.
- PostgreSQL migration, distributed dispatch, per-tenant quotas, token/cost accounting and provider health probes remain production gates.
- No pytest, Ruff, integration, load or security scan has been executed for this change.
