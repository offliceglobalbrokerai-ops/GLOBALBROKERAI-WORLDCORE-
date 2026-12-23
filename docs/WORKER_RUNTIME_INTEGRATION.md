# Worker Runtime Integration

## Ownership and control

OMEGA owns the supervisory API and invokes the existing AgentFleet. AgentFleet uses the existing durable AgentTaskStore; no second queue or independent scheduler is introduced. Authenticated application routes pass the verified account owner and tenant identifiers into OMEGA.

## Task lifecycle

`queued -> running -> succeeded`
`queued -> running -> queued` (retry with backoff)
`queued/running -> cancelled` (owner cancellation)
`running -> failed` (attempt budget exhausted or permanent terminal condition)

Claim tokens fence every lease renewal and terminal write. A cancelled or superseded worker cannot overwrite the durable task state.

## Scheduling

AgentFleet's bounded dispatcher launches at most its configured worker count. AgentTaskStore additionally enforces global and per-tenant running caps atomically. The scheduler prefers tenants with fewer active tasks to reduce single-tenant queue monopolization.

## Handler boundary

The host explicitly injects trusted asynchronous handlers by agent ID. The runtime does not automatically execute plugin manifests or agent instruction text. If a handler needs tenant plugin functionality, it must call the existing `TenantPluginRuntimePolicy` and `PluginProcessSupervisor` boundary; the default configuration denies plugin execution until an operator supplies an external sandbox launcher. PICO and other services may submit and observe tasks only through authenticated application contracts; they do not receive direct access to claim tokens or raw store connections.

## Verification status

This document describes the intended and implemented code contracts in this branch. It does not certify tests, load behavior, OS-level isolation, multi-host operation or production readiness. Those require execution evidence and, for untrusted code, a configured and independently audited external sandbox launcher with OS-enforced controls.
