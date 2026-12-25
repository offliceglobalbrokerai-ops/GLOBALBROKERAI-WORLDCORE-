# OMEGA ↔ AI Orchestrator contract bridge

## Status

This is an additive pre-test integration layer on top of the OMEGA control-plane and
AI Orchestrator 001 branch. It does not merge or rewrite either source branch.

The bridge is wired into the existing authenticated synchronous and asynchronous
AI Orchestrator execution endpoints. It is not exposed as an unauthenticated
route. The current API adapter maps an authenticated personal account to its own
tenant; organization/workspace authorization is not yet connected to this bridge.

## Components

- `worldcore/platform_contracts.py`: stable module IDs, semantic versions,
  module manifests, dependency validation, scoped request envelopes and payload
  size/expiry checks.
- `worldcore/platform_bridge.py`: `GovernedOrchestratorBridge`, which validates
  a request, checks the OMEGA kernel capability grant, calls a mandatory
  principal/tenant authorization callback, records a minimal OMEGA audit event,
  and only then dispatches to the AI Orchestrator runtime.
- `tests/test_platform_contracts.py` and `tests/test_platform_bridge.py`:
  focused regression coverage for dependency graphs, expiry, contract mismatch,
  payload limits, tenant mismatch, policy denial and principal denial.

## Host wiring

The API host constructs the bridge with:
1. the live `OmegaControlPlane`;
2. the live `CentralCoordinationRuntime`;
3. an authorization callback that accepts only the authenticated personal
   account's own tenant;
4. an idempotency-claim callback backed by the durable SQLite idempotency table.

The principal callback receives `principal_id`, `tenant_id`, `workspace_id` and
`operation`. In the current personal-account adapter, both principal and tenant
are derived from the authenticated session, and workspace scope must be absent.
A request body's principal or tenant fields are not proof of identity. The
idempotency callback receives `(tenant_id, idempotency_key)` and atomically
rejects replays using SQLite's unique constraint. Clients should send the
`Idempotency-Key` HTTP header for retry-safe requests; when omitted, the API
creates a unique per-request key, which does not deduplicate client retries.

Before dispatch, OMEGA's kernel capability policy must grant the requested
capability to the caller module. Missing grants are denied. The bridge enforces
the tenant scope again in the payload passed to the Orchestrator and rejects a
conflicting payload tenant.

## Security and limits

- Registration and manifest validation do not grant capabilities.
- The bridge does not authenticate users; the host callback is mandatory.
- The bridge does not authorize a legal, financial or other business decision.
- The bridge does not enable shell execution or external provider access.
- The audit event excludes prompt and payload contents.
- The bridge requires an idempotency key and a durable atomic claim callback.
- The bridge currently supports contract version `1.0.0`.
- Organization/workspace membership integration and a retention policy for the
  idempotency table remain outstanding.
- The API integration test is authored but has not been executed.

## Validation state

Tests have been authored but have not been executed in this environment.
Do not mark this bridge production-ready until local pytest, Ruff, tenant-isolation,
API integration and security review pass on the exact branch commit.
