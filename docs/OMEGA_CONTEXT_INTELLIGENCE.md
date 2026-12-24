# OMEGA Context Intelligence

## Scope

OMEGA now has a persistent context layer for supervisory memory. It complements the existing deterministic Central Brain, durable specialist task queue, IntelligenceStore, approval records, kernel registry, and kernel audit log. It does not replace any of those systems.

## Capabilities

- **Decision memory:** records a subject, decision, rationale, evidence references, actor, and timestamp.
- **Conflict detection:** a new decision for the same subject that differs from the previous decision opens a high-severity review conflict. It does not choose a winner or execute either decision.
- **Module graph:** exposes live module nodes and dependency edges from the kernel registry. Additional semantic module relations can be stored separately.
- **Agent review records:** records accepted, rejected, needs-revision, or pending outcomes with findings and evidence references. A task can only be accepted if its durable task state is succeeded.
- **Conflict register:** records severity, source, status, and resolution. Only open conflicts can be resolved or dismissed.
- **Persistence:** SQLite storage uses the kernel database path; shared in-memory SQLite is supported for tests and ephemeral runs.

## API

- `POST /omega/context/decisions`
- `GET /omega/context/decisions`
- `POST /omega/context/module-relations`
- `GET /omega/context/module-relations`
- `GET /omega/context/module-graph`
- `POST /omega/context/agent-tasks/{task_id}/review`
- `GET /omega/context/agent-reviews`
- `POST /omega/context/conflicts`
- `GET /omega/context/conflicts`
- `POST /omega/context/conflicts/{conflict_id}/resolve`

All routes are behind the existing API token middleware when API tokens are configured.

## UI

The OMEGA panel now displays context-memory counts, lets an operator record a decision, lists open conflicts, and reports the number of live dependency edges. It keeps execution disabled.

## Safety boundaries

- Context records are supervisory metadata, not executable instructions.
- An agent review is a record, not an execution grant.
- Decision conflicts are surfaced, never silently reconciled.
- Module graph data is read from the kernel registry.
- Kernel capability checks, lifecycle validation, and audit remain authoritative.
- No agent handler, external model, payment, production deployment, or arbitrary command is started by these context APIs.

## Verification status

Regression tests were added in `tests/test_omega_context.py`. They have not yet been executed in a local test environment. No GitHub Actions workflow was added or run.
