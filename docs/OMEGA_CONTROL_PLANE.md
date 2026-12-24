# OMEGA local AI workforce control plane

OMEGA is the lifecycle authority for the local AI task-worker fleet. The
implementation is in `worldcore/ai/omega.py`; it composes the existing
`TaskWorkerSupervisor` and `AIOrchestrator` rather than duplicating queue,
provider, or lease logic.

## Responsibilities

- Explicitly start and gracefully stop the configured bounded worker fleet.
- Report worker lifecycle, processed/succeeded/failed/retried/cancelled/
  dead-lettered counts, lifetime worker errors and consecutive errors.
- Return to healthy `running` status after a worker completes a successful
  poll following a transient exception.
- Mark the fleet `degraded` if any configured worker exits unexpectedly or
  the orchestrator becomes unavailable.
- Report orchestrator capacity counters and explicitly registered provider names.
- Apply durable round-robin scheduling between personal accounts and organizations.
- Enforce a configurable maximum number of active claims per account or
  organization while preserving priority ordering inside each scope.
- Restrict control-plane status and lifecycle actions to configured platform
  operators.
- Expose operational state without task prompts, generated results, credentials,
  tokens, or provider error messages.
- Keep provider selection and task execution inside the existing orchestrator
  and worker contracts.
- Expose the bounded retry, lease heartbeat, cooperative cancellation and
  SQLite dead-letter policy in its privacy-safe reliability snapshot.

OMEGA does not execute arbitrary commands, grant plugin permissions, make legal
or financial decisions, select an implicit provider, or start background work
during application construction. It is process-local; SQLite leases remain the
coordination boundary across multiple processes.

## HTTP interface

- `GET /omega/status` — privacy-safe aggregate status.
- `POST /omega/workers/start` — explicitly start the worker fleet; returns
  HTTP 409 if the lifecycle is no longer startable.
- `POST /omega/workers/stop` — request shutdown and wait up to five seconds.
  The response includes `shutdown_complete`; a false value means a worker is
  still exiting and the caller should poll status or request stop again.

All three routes require an authenticated WORLDCORE account whose user ID is
listed in the comma-separated `WORLDCORE_OMEGA_ADMINS` environment variable.
Organization membership alone does not grant platform-wide worker control.
Successful operator start/stop requests and their outcomes are written to the
kernel audit event stream with the operator ID and aggregate worker counts.
The `/omega/` routes use account-session authentication rather than the
legacy global bearer-token path. The account must satisfy the existing MFA
requirements when MFA is enabled or privileged organization membership
requires it. An unlisted account receives HTTP 403; a missing or invalid
account session receives HTTP 401. Keep the operator list restricted to
trusted platform administrators.

## Lifecycle and defaults

Application construction creates OMEGA in the `ready` state but does not start
threads. The initial fleet has one worker, a two-second idle poll interval, a
60-second provider request timeout, a 120-second task lease, a maximum of
three claims for an expired task and at most two simultaneous active claims
per personal account or organization. The retry backoff defaults to two
seconds initially and 300 seconds maximum. Configure the application fleet
with `WORLDCORE_OMEGA_WORKERS` (1-64), the scope limit with
`WORLDCORE_OMEGA_MAX_RUNNING_PER_SCOPE` (1-64), and retry delays with
`WORLDCORE_TASK_RETRY_BASE_SECONDS` and
`WORLDCORE_TASK_RETRY_MAX_SECONDS`. Invalid values fail application
construction instead of silently falling back. The local CLI exposes the
same retry policy through `--retry-base-seconds` and `--retry-max-seconds`,
and the same scope policy through `--max-running-per-scope` (1-64).
Global unowned tasks are not subject to an account quota. Shutdown first stops OMEGA's worker fleet,
then shuts down an application-owned orchestrator.

The worker fleet is single-start. After stop has been requested, it cannot be
restarted in place; create a new application/control-plane instance instead.

## Verification

Focused tests cover inert construction, explicit start, clean and timed-out
shutdown, restart rejection, privacy-safe status, and the HTTP lifecycle
endpoints. These tests are source-level additions; they are not a claim that
pytest or Ruff has been run in the target Termux/Ubuntu environment.


## Fair queue and capacity governance

Schema migration 7 creates the durable `task_scheduler_state` cursor and a
scope/status index. Migration 8 adds an expression index over the normalized
scope key, status and lease expiry so per-scope active-capacity checks remain
indexed as the task table grows. Each general worker claim selects the next eligible scope
after the last served scope, wrapping to the first eligible scope when needed.
Within a selected scope, tasks are ordered by descending priority and then
FIFO creation order. The cursor update and task lease claim share the same
`BEGIN IMMEDIATE` transaction, so concurrent local processes cannot advance
the cursor or claim the same task outside the SQLite serialization boundary.

A scope is an organization when `tenant_id` is present, otherwise a personal
account when `owner_id` is present. Tasks without either identifier belong to
the global unowned queue and are not constrained by per-account concurrency.
Expired leases do not consume active capacity. Direct single-task execution
uses the same per-scope concurrency check but does not move the global
round-robin cursor.

This is fair turn-taking between eligible scopes, not weighted scheduling,
strict latency guarantees, cross-host distributed coordination, or a billing
quota. Priority applies within a scope; it cannot permanently starve another
eligible scope. The cursor is local SQLite state and is shared by processes
that use the same database file.


## Reliability controls

The OMEGA reliability snapshot reports the configured maximum attempts,
initial and maximum retry delay, whether lease heartbeats are enabled, the
cooperative cancellation model and the SQLite dead-letter store. It does not
include task prompts, generated results, provider URLs or exception messages.

Transient provider availability, timeout and transport errors are retried by
the task worker with bounded exponential backoff. Invalid provider selection
and validation errors are terminal. A retry is only scheduled while the
current lease token is valid. Exhausted retries are terminal and produce a
dead-letter metadata record. Expired leases that exhaust the attempt budget
are also dead-lettered when the next claim transaction performs recovery.

Account owners can cancel their personal tasks. Organization members with
task execution permission can request cancellation for tasks in that
organization. Queued tasks become terminal immediately; running tasks receive
a cancellation request and are finalized after the synchronous provider call
returns. Lease heartbeat renewal is fenced by the current lease token and
stops when execution exits.


## Central kernel authority integration

OMEGA is now explicitly bound to the application Kernel instance after kernel
construction. Its privacy-safe status includes a metadata-only
`central_authority` inventory. The operator-only
`GET /omega/modules` endpoint returns registered module IDs, versions,
lifecycle states and dependency metadata. Operator-only
`POST /omega/modules/{module_id}/enable` and `/disable` endpoints coordinate
module lifecycle transitions through the Kernel registry. Dependency order,
version constraints, persistence and kernel audit events remain enforced by
Kernel. These operations change administrative lifecycle metadata; they do
not import, initialize or execute module code.

The binding rejects replacement with a second Kernel instance in the same
OMEGA process. This prevents accidental split control planes inside one
application process. The current implementation is still a single-process
coordinator: it does not yet provide distributed leader leases/epochs,
cross-host fencing, a durable command journal, or a versioned cross-module
event outbox. The kernel EventBus remains synchronous and in-process.
Module inventory is metadata visibility, not proof that a module is running
or healthy. These capabilities remain incomplete and must not be represented
as production-complete global authority.


## OMEGA module registry operations

The OMEGA registry interface provides the administrative metadata lifecycle
over the existing Kernel registry:

- GET /omega/modules lists module IDs, versions, lifecycle states,
  dependencies, dependency constraints, and aggregate state counts.
- POST /omega/modules registers a declarative module descriptor.
- POST /omega/modules/{module_id}/enable enables a module after dependency
  and version checks.
- POST /omega/modules/{module_id}/disable disables a module only when no
  enabled dependents require it.
- DELETE /omega/modules/{module_id} unregisters a disabled module only when
  no dependent modules remain.

Every OMEGA registry route requires an authenticated platform operator listed
in WORLDCORE_OMEGA_ADMINS. Registration and removal also append an
operator-attributed OMEGA audit event. Kernel remains the source of truth for
validation, persistence, dependency safety, and lifecycle events.
Registration is metadata-only: it does not import, initialize, or execute
module code. Inventory state is administrative lifecycle state, not runtime
health or proof of a running service.

Focused source tests cover registration, dependency metadata, state counts,
safe removal, and the requirement that OMEGA be bound to Kernel. Tests have
not been executed in the target environment.


## Central policy decision authority

OMEGA is explicitly bound to the application's durable
`CentralPolicyDecisionService`. The operator-only
`POST /omega/decisions/evaluate` endpoint accepts a bounded, data-only
policy request and returns the policy effect, reason, obligations and durable
decision ID. The policy service remains the decision engine: exact-scope
rules are evaluated, explicit deny wins, missing allow rules deny, and a
decision-journal write failure converts the result to deny. OMEGA records a
separate operator-attributed kernel audit event containing only the decision
ID and outcome metadata. This endpoint evaluates policy only; it does not
execute the requested action or bypass the target module's own authorization.


## Persistent AI agent registry

OMEGA now maintains a SQLite-backed declarative agent registry. On first
initialization it seeds the existing workforce specialist catalogue without
changing its execution behavior. Operator-created profiles include a
canonical ID, version, declared capabilities, supported task types and an
autonomy label limited to L0-L2. The operator-only routes are
`GET /omega/agents`, `POST /omega/agents`, and the per-agent
`/enable` and `/disable` lifecycle routes. Mutations are recorded in the
Kernel audit stream with the operator identity.

Registry membership and enabled state are administrative metadata only.
They do not grant tools, permissions, provider access, or execution rights;
agent execution remains governed by the existing workforce and Kernel
authorization paths. The registry persists in the application's SQLite
database. Focused source tests cover seeding, persistence, lifecycle changes
and invalid/duplicate profile rejection; tests have not been run here.


## OMEGA end-to-end coordination, approvals, journal and recovery

The six additional control-plane capabilities are now represented by durable
SQLite-backed workflows and operator-only APIs:

1. **Agent coordination:** `POST /omega/agent-tasks` matches enabled agents
   to declared task types, creates a transparent three-step plan, and records
   assignments. It does not invoke models or execute agent code.
2. **Priority scheduler:** `GET /omega/agent-tasks` lists the persistent
   queue; `POST /omega/agent-tasks/{id}/claim` atomically claims queued work
   with a five-minute coordinator lease. Priorities are bounded to -1000..1000.
3. **Result review:** `POST /omega/agent-tasks/{id}/review` records accepted,
   rework or rejected outcomes. Rework returns a task to the queue.
4. **Risk approvals:** `POST /omega/approvals` records sensitive-operation
   requests (payments, transfers, publication, deletion, deployment and
   similar actions); `GET /omega/approvals` lists them and
   `POST /omega/approvals/{id}/decision` records an explicit operator
   approval or rejection. Approval is not execution.
5. **Durable command journal:** `POST /omega/commands` and
   `GET /omega/commands` persist command metadata and outcomes, with
   idempotency-key protection against duplicate submission.
6. **Monitoring and recovery:** `GET /omega/monitor` aggregates worker,
   agent-task, approval, command and recovery states. `POST /omega/recovery`
   records a bounded recovery plan; `POST /omega/recovery/{id}/advance`
   records recovered/retryable/terminal outcomes with capped exponential
   backoff. It deliberately does not restart components automatically.

Every endpoint is restricted to configured OMEGA platform operators and
mutations emit actor-attributed Kernel audit events. The task coordinator
creates plans and assignments only: no specialist model execution is implied.
A recorded approval never triggers a payment or other side effect. Recovery
records never restart a worker or module. These explicit boundaries prevent
administrative metadata from being mistaken for execution authority.

Focused source tests cover assignment, claim, review, journal idempotency,
approval gates, bounded recovery and monitoring. Tests have not been run in
the target environment; no production readiness claim is made.


The scheduler also exposes `POST /omega/agent-tasks/claim-next`, which
atomically claims the highest-priority queued task and uses FIFO ordering for
equal priorities. Command journal entries can move through recorded, running,
completed, failed or cancelled states using
`POST /omega/commands/{command_id}/transition`; these transitions record
outcomes only and do not invoke external actions.
