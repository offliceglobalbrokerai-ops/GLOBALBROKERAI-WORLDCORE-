# Worker Runtime API

The authenticated HTTP surface is owned by `worldcore/app.py`; OMEGA delegates to the existing AgentFleet and AgentTaskStore.

## Personal tasks

- `POST /omega/agent-tasks` — submit a task for the authenticated account.
- `GET /omega/agent-tasks` — list tasks for the authenticated account.
- `GET /omega/agent-tasks/{task_id}` — read an owned task.
- `DELETE /omega/agent-tasks/{task_id}` — cancel an active owned task.
- `GET /omega/agent-tasks/{task_id}/events` — read the owner's lifecycle audit events.

## Organization tasks

- `POST /organizations/{organization_id}/omega/agent-tasks` — submit after membership validation.
- `DELETE /organizations/{organization_id}/omega/agent-tasks/{task_id}` — cancel after membership validation and owner matching.
- `GET /organizations/{organization_id}/omega/agent-tasks/{task_id}/events` — read audit events after membership and owner checks.

The authenticated account ID is the owner identifier. Organization scope is resolved by the tenant access service; callers cannot select an arbitrary owner ID. The global OMEGA status endpoint exposes aggregate worker counts only; it does not expose per-task identifiers, errors or owner metadata. Missing or out-of-scope task reads return not found rather than disclosing another tenant's task.

## Internal host API

Trusted application code may call `OmegaControlPlane.submit_agent_task`, `run_agent_tasks`, `list_agent_tasks`, `get_agent_task` and `cancel_agent_task`. Handler registration is performed on AgentFleet by the host. There is intentionally no public endpoint that lets an ordinary user dispatch the entire cross-tenant queue.

## Limits

Task objective: 1–20,000 characters. Result: at most 1 MiB of JSON. List limits are bounded by the HTTP route. Runtime timeout, lease and concurrency values are host configuration.
