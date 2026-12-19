# WORLDCORE AI Workflow Executor

Status: implementation committed; tests are source-only and have not been run.

## Scope

`worldcore.ai.workflow_executor.AIWorkflowExecutor` connects the existing
tenant-scoped `WorkflowStore` to the existing `AIOrchestrator`. The app
registers it as `app.state.workflow_executor`; creating the app does not start
a background worker or dispatch work automatically.

The adapter accepts only these workflow capabilities:

- `ai.generate`
- `ai.analyze`
- `ai.summarize`

It requires a tenant, run, step, worker principal, provider, and model. The
workflow store performs the capability check and verifies the step's sequence,
approval state, retry/backoff state, and lease before the model is invoked.
The executor records provider, model, adapter version, and generated text in
the workflow step result.

## Security boundary

- A worker principal must receive the matching tenant capability grant from an
  organization administrator.
- A step with another capability (for example `supplier.activate`) is rejected
  before the step is claimed. This adapter does not pretend to execute business
  actions it cannot perform.
- Approval-required steps remain blocked until an authorized human approves.
- The model prompt labels workflow input as untrusted data and explicitly
  prohibits claims of external action completion.
- No arbitrary Python, shell, SQL, plugin invocation, payment, email, supplier
  activation, or other external side effect is executed.
- Provider/model are explicit inputs to the supervisor; no implicit provider
  fallback is performed by this adapter.

## Example local supervisor invocation

```python
executor = app.state.workflow_executor
result = executor.run_step(
    tenant_id=organization_id,
    run_id=workflow_run_id,
    step_key="analyze",
    worker_ref="configured-ai-worker-principal",
    provider="ollama",
    model="configured-local-model",
)
```

The worker principal must have an active `ai.generate`, `ai.analyze`, or
`ai.summarize` grant matching the step's required capability. The executor is
an explicit callable; it does not poll the queue or start threads on import.

## Required external acceptance tests

1. A capability-granted AI step runs and stores provider/model/result metadata.
2. Missing capability prevents claim and provider invocation.
3. Human approval remains mandatory for approval-required steps.
4. A non-AI capability is rejected without claiming the step.
5. The previous workflow step must succeed before the next step can execute.
6. Tenant A cannot execute or read Tenant B workflow runs.
7. Provider failure is recorded through the workflow retry policy.
8. Stale lease owner cannot submit an outcome.
9. Idempotency key and step action idempotency key remain stable across retry.
10. App startup registers the executor without starting a background thread.

## Known limitations

- No automatic dispatcher/poller, durable workflow-to-task queue bridge, or
  supervisor process is included yet.
- AI step execution uses the workflow engine's bounded lease. Long-running
  model calls that exceed the lease require a future workflow lease heartbeat.
- No business-side-effect adapters are connected. Those require provider-specific
  authorization, idempotency, reconciliation, cancellation, and audit evidence.
- This is not exactly-once execution across remote model providers.
- No tests, builds, browser checks, security scans, or GitHub Actions were run.
