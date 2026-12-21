# AI Orchestrator X

Status: implementation updated on `worldcore-development`; execution tests have not been run in this environment.

## Responsibility

The orchestrator is the single controlled entry point for model generation. It validates requests, routes to exactly one explicitly selected provider, applies bounded concurrency admission, validates provider response identity and size, and returns a normalized result.

## Implemented controls

- Explicit provider registration and explicit provider selection; no implicit cloud or paid fallback.
- Canonical provider/model identifiers and bounded UTF-8 prompt size.
- Finite request timeout between 0.1 and 600 seconds.
- Configurable concurrency limit from 1 to 32; default is four concurrent generations.
- Provider response must use the requested provider and model and contain non-empty UTF-8 text.
- Provider output is limited to 1 MiB.
- Provider registration and registry reads are thread-safe.
- Provider exceptions remain typed exceptions; API and worker boundaries persist sanitized exception class names.
- The orchestrator performs text generation only. It does not execute tools, arbitrary code, plugins, shell commands, payments, messages, or legal decisions.

## API and tenant security

The task API requires an authenticated WORLD CORE account session. Personal tasks are scoped to `user:<user_id>`; organization tasks remain scoped to the authorized organization. A user cannot list or retrieve another user's personal task by guessing its task ID. Organization task routes continue to resolve organization membership and role before access.

## Existing execution layers

- `TaskWorker`: atomically claims task rows and renews the lease while a provider call is active.
- `worldcore-worker`: explicit local supervisor process; supports one-shot and polling modes.
- `AIWorkflowExecutor`: executes only `ai.generate`, `ai.analyze`, and `ai.summarize` workflow steps through the authenticated organization route `/organizations/{organization_id}/workflow-runs/{run_id}/steps/{step_key}/run-ai`, subject to tenant capability grants, leases, sequence and human approval.
- `AI_WORKFORCE`: multi-specialist planning/execution layer, distinct from the low-level provider orchestrator.

## Known limitations / release gates

- Provider timeout enforcement depends on each provider adapter honoring the timeout argument. Python cannot safely terminate an arbitrary in-process provider call.
- No implicit provider fallback or model auto-selection is provided.
- The task queue is SQLite-backed and is suitable for local/single-host operation, not a distributed multi-host queue.
- Workflow steps are not yet dispatched by the task queue; workflow execution remains an explicit supervisor call.
- Remote model execution cannot be guaranteed exactly once if the provider completes but the worker loses its lease before persisting the result.
- PostgreSQL migration, distributed queueing, per-tenant quotas, token/cost accounting, provider health probes and load-aware model routing remain future production gates.
- No pytest, Ruff, frontend build, integration test, load test, or security scan was executed during this GitHub-only change. Do not mark the module production-ready until local validation passes.
