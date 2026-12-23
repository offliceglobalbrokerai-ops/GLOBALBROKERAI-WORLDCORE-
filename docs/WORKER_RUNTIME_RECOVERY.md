# Worker Runtime Recovery

## Failure cases

- **Handler exception**: store the failed attempt and requeue with capped exponential backoff while attempts remain.
- **Attempt budget exhausted**: transition to terminal `failed`.
- **Worker process disappears**: a later recovery pass detects an expired lease and requeues or fails according to the attempt budget.
- **Owner cancellation**: transition queued/running work to `cancelled`, clear the claim token and reject late completion.
- **Lost lease heartbeat**: the handler coroutine is cancelled and cannot commit using the invalidated token.
- **Malformed or oversized result**: JSON encoding/size validation rejects it; the attempt is treated as a handler failure.

## Restart procedure

1. Stop the host process cleanly where possible.
2. Preserve a consistent backup of the agent SQLite database.
3. Restart the host; AgentFleet invokes stale-lease recovery during initialization.
4. Inspect OMEGA status and task states.
5. Confirm queued tasks are eligible and terminal tasks remain terminal.

## Operational caveats

Recovery runs at AgentFleet initialization and is not a distributed consensus protocol. A live handler that blocks the event loop can delay heartbeat and timeout processing. SQLite supports the local single-host deployment model; multi-host failover requires a database adapter with transactional claim and fencing guarantees.
