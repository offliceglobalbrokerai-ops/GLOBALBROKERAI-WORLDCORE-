# Initial static findings

Status: preliminary source review only. No test suite or runtime checks have been executed.

## High: TaskStore unscoped methods cross tenant boundaries
File: `worldcore/database.py`

Evidence:
- `list_tasks(tenant_id=None)` selects every task, including organization-owned tasks.
- `get_task(..., tenant_id=None)` reads a task without checking whether its tenant_id is NULL.
- `claim_task` selects and updates queued tasks without a tenant predicate.
- `set_task_state` reads and updates task state by task_id only.

Impact: Free Core/local task APIs and worker calls can potentially see or mutate organization-owned tasks. Task IDs are UUIDs, but identifier unpredictability is not an authorization boundary.

Required repair:
- Treat tenant_id=None as the Free Core scope (`tenant_id IS NULL`).
- Apply the same tenant predicate to select, claim, update, and final read operations.
- Propagate tenant_id through TaskWorker execution and completion.
- Add regression tests proving local calls cannot access tenant tasks and one tenant cannot access another tenant's tasks.

## High: PICO unscoped methods cross tenant boundaries
File: `worldcore/pico/store.py`

Evidence:
- `list_observations(..., tenant_id=None)` queries by metric_id only.
- `list_metrics(tenant_id=None)` aggregates all tenants.
- `delete_metric(..., tenant_id=None)` deletes observations for all tenants.

Impact: Free Core/local PICO endpoints can expose, aggregate, or delete organization-owned observations.

Required repair:
- Treat tenant_id=None as the Free Core scope (`tenant_id IS NULL`).
- Apply the predicate consistently to reads, aggregates, and deletes.
- Add tests proving local PICO operations see and mutate only local rows.

## Scope and limitations
This is not a complete audit. It records confirmed issues from the first focused inspection of TaskStore and PICO. Kernel, API authorization, plugin execution/sandboxing, authentication, intelligence stores, frontend, scripts, packaging, and all remaining tests still require file-by-file review.

No GitHub Actions, merge, deployment, or production operation was performed.
