# OMEGA local AI workforce control plane

OMEGA is the lifecycle authority for the local AI task-worker fleet. The
implementation is in `worldcore/ai/omega.py`; it composes the existing
`TaskWorkerSupervisor` and `AIOrchestrator` rather than duplicating queue,
provider, or lease logic.

## Responsibilities

- Explicitly start and gracefully stop the configured bounded worker fleet.
- Report worker lifecycle, processed/succeeded/failed counts and worker errors.
- Report orchestrator capacity counters and explicitly registered provider names.
- Expose operational state without task prompts, generated results, credentials,
  tokens, or provider error messages.
- Keep provider selection and task execution inside the existing orchestrator
  and worker contracts.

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

The existing API-token middleware protects these routes when tokens are
configured or the request is remote. A read-only token can inspect status but
cannot start or stop workers. Local deployments without configured tokens
retain their existing loopback trust boundary.

## Lifecycle and defaults

Application construction creates OMEGA in the `ready` state but does not start
threads. The initial fleet has one worker, a two-second idle poll interval, a
60-second provider request timeout, a 120-second task lease and a maximum of
three claims for an expired task. Shutdown first stops OMEGA's worker fleet,
then shuts down an application-owned orchestrator.

The worker fleet is single-start. After stop has been requested, it cannot be
restarted in place; create a new application/control-plane instance instead.

## Verification

Focused tests cover inert construction, explicit start, clean and timed-out
shutdown, restart rejection, privacy-safe status, and the HTTP lifecycle
endpoints. These tests are source-level additions; they are not a claim that
pytest or Ruff has been run in the target Termux/Ubuntu environment.
