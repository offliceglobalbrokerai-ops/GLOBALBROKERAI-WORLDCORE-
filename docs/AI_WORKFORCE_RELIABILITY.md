# AI Workforce Reliability & Recovery

## Purpose

This chapter defines durable recovery for local WORLDCORE AI tasks. The
implementation is shared by `TaskStore`, `TaskWorker`, the local worker
supervisor and the OMEGA application control plane. It does not introduce a
remote queue, cloud dependency, implicit provider fallback or background
service during application construction.

## Task lifecycle

A task follows these durable transitions:

- `queued` to `running`: an atomic SQLite claim creates a lease token,
  increments the attempt counter and records the lease expiry.
- `running` to `succeeded`: only the current, unexpired lease owner can
  commit the result.
- `running` to `queued`: a retryable provider failure is returned to the
  queue with a persisted `next_attempt_at` time and cleared lease metadata.
- `running` to `failed`: a permanent failure, cancellation or exhausted
  retry budget is finalized under the current lease.
- expired `running` to `running`: another worker can reclaim the task after
  lease expiry, subject to the attempt budget and scope concurrency cap.
- expired `running` to `failed`: a claim transaction fails the task when
  its attempt budget has already been exhausted.

Terminal tasks are never claimed again. Repeated finalization with a stale
lease token is rejected.

## Retry policy

The worker retries only errors that indicate provider availability, timeout or
transport failure: `ProviderUnavailable`, `TimeoutError`,
`ConnectionError` and `OSError`. Provider selection errors and request
validation errors are terminal; there is no implicit provider substitution.

The default attempt budget is three claims. Retry delay uses bounded
exponential backoff:

`min(retry_max_seconds, retry_base_seconds * 2 ** (attempt_count - 1))`

Defaults are two seconds initially and 300 seconds maximum. The values are
validated and may be configured through the application environment:

- `WORLDCORE_TASK_RETRY_BASE_SECONDS`
- `WORLDCORE_TASK_RETRY_MAX_SECONDS`

The local CLI exposes the equivalent `--retry-base-seconds` and
`--retry-max-seconds` options. Delays are persisted in SQLite, so a process
restart does not make a not-yet-due task eligible early. A retry is only
accepted while the caller owns the current, unexpired lease.

When the attempt budget is exhausted, the task becomes `failed` and a
metadata-only row is written to `task_dead_letters`. The dead-letter record
contains the task ID, normalized scope key, attempt count, sanitized error
class and failure time. It does not duplicate prompts, generated results,
credentials or provider response bodies. Expired leases that exhaust the
attempt budget are recorded during the next claim transaction.

## Lease heartbeat and fencing

Each worker starts a bounded heartbeat thread for the duration of a provider
call. The heartbeat periodically extends the lease and records
`heartbeat_at`. Both heartbeat and finalization require the current lease
token and a lease that has not already expired. A worker that resumes after
another worker has reclaimed its task cannot extend or finalize the newer
lease. The heartbeat thread is stopped and joined when execution exits.

Providers must still enforce the request timeout passed by the orchestrator.
Heartbeat is a lease ownership mechanism, not permission for a provider call
to run forever. The existing at-least-once delivery boundary remains: a
provider side effect can be repeated if the process dies after the provider
finishes but before the task result commits. Side-effecting integrations must
be idempotent or independently protected.

## Cancellation

The authenticated personal endpoint is
`POST /tasks/{task_id}/cancel`. Organization cancellation is
`POST /organizations/{organization_id}/tasks/{task_id}/cancel` and requires
the existing organization member permission.

Queued tasks become terminal immediately with the sanitized error code
`TaskCancelled`. Running tasks receive a durable cancellation request. The
current synchronous provider interface cannot forcibly interrupt an in-flight
network call; the worker checks the request before execution and again after
the provider returns, then discards a late result and finalizes cancellation.
Cancellation is not recorded as a provider failure and does not create a
dead-letter record. A stale/expired running lease is cancelled immediately
rather than carrying a request into a later claim.

## Dead-letter access

Personal dead letters are listed by
`GET /tasks/dead-letters/list`. Organization dead letters are listed by
`GET /organizations/{organization_id}/tasks/dead-letters/list`. Both use
the same account-session authentication and ownership or tenant-access checks
as the corresponding task APIs. Results are limited to metadata and bounded
to 200 records per request. There is no automatic replay of dead-lettered
tasks; any future replay operation must be explicit, authorized and audited.

## Storage and migration

Schema migration 9 adds:

- `tasks.next_attempt_at` for durable retry scheduling;
- `tasks.cancel_requested_at` for cooperative cancellation;
- `tasks.heartbeat_at` for lease renewal evidence;
- an index for due retries and a cancellation lookup index;
- `task_dead_letters` for terminal failure metadata, indexed by account or
  organization scope and failure time.

The migration is additive and uses the existing checksummed migration
mechanism. The SQLite write transaction is the serialization boundary for
claims, retry transitions, cancellation requests and lease renewal.

## Security and operational boundaries

Task reads, cancellation and dead-letter listing remain scoped to the
authenticated account or authorized organization. OMEGA operator controls
remain separate from organization membership. Error storage uses exception
class identifiers rather than exception messages. The reliability snapshot
exposes policy values only and does not expose task content.

The supervisor remains process-local. Processes sharing one SQLite database
coordinate claims and state transitions through SQLite, but this is not a
cross-host distributed queue. Application construction remains inert;
workers start only through an explicit OMEGA start action or explicit local
CLI invocation.

## Verification coverage

Focused tests cover durable due-time scheduling, retry exhaustion, dead-letter
creation, lease-token fencing, heartbeat renewal, queued and running
cancellation, transient provider recovery, cancellation during a provider
call, and account-scoped dead-letter API access. Source changes are not a
claim that pytest or Ruff passed; those commands must be run in the target
local Termux/Ubuntu environment.
