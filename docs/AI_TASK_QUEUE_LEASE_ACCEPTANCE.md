# AI Task Queue Lease Recovery — Acceptance Pack

Status: implementation committed; execution tests intentionally not run.

## Implemented contract

- Task claims are atomic within the shared SQLite database.
- Each claim has a canonical worker identity and an expiring UTC lease.
- Claim attempts are counted. The default maximum is three.
- A different worker may reclaim an expired lease while attempts remain.
- The previous worker is fenced from renewing or completing after ownership changes.
- The active worker renews its lease during provider generation.
- Expiration of the final attempt moves the task to `failed` with
  `LeaseExpiredMaxAttempts`; the queue does not retry indefinitely.
- Legacy rows left in `running` without lease metadata are made reclaimable
  during schema initialization.

## Required external test scenarios

1. Two workers race to claim one queued task; only one receives it.
2. A worker crashes after claim; another worker reclaims after lease expiry.
3. The old worker attempts success after reclaim; the write is rejected.
4. The old worker attempts failure after reclaim; the write is rejected.
5. The current worker renews its lease; a different worker cannot renew it.
6. A lease expires repeatedly; the task fails at the configured maximum.
7. A provider call exceeds the original lease duration; heartbeat keeps the
   current worker lease valid.
8. The provider raises an exception; the current owner records a sanitized
   failure and the lease is cleared.
9. A pre-lease database contains a running task with no lease metadata; startup
   makes it reclaimable.
10. Two processes sharing one SQLite database do not both own the same active
    lease.

## Boundaries and non-goals

- This queue is SQLite-backed; it is not a distributed broker or multi-host
  scheduler.
- A provider call can finish remotely while its worker crashes before persisting
  the result. Local leases cannot provide exactly-once remote execution.
- Provider exceptions are terminal for the current task attempt; automatic
  provider-error retry policy and dead-letter administration are not included.
- Workflow Engine steps are not yet dispatched through this task queue.
- No arbitrary shell/code execution is introduced.
- No tests, builds, browser checks, security scans, or GitHub Actions were run
  as part of this implementation.
