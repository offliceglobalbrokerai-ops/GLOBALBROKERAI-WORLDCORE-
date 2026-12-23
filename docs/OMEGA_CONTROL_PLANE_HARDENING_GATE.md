# OMEGA control-plane hardening gate

Status: engineering acceptance specification; implementation and deployment are NOT approved by this document.

Baseline reviewed: PR #59, commit `b46d2b4de6bf66344f9512a2acd54fce2fcad525`.
Review date: 2026-12-23.

## 1. Authority model

OMEGA is the single supervisory coordinator for module lifecycle, agent task coordination, service inventory, health aggregation, dependency ordering, and recovery orchestration.

OMEGA is not a root of trust. It must not:
- grant itself privileges or change its own trust roots;
- bypass the independent identity, policy decision, policy enforcement, approval, or audit layers;
- execute plugin code inside the API process;
- own user credentials, payment state, legal decisions, or unrestricted host execution;
- report a component as healthy merely because it is registered or initialized.

The kernel enforces bounded local operations and persistence. Identity establishes the initiating principal. Policy decides whether that principal may perform the requested action. Enforcement checks the decision at the operation boundary. Independent approval is required for designated high-impact actions.

## 2. Required command envelope

Every privileged command must carry and validate:
- authenticated principal ID and authentication method;
- tenant/organization ID where applicable;
- target resource and exact action;
- request/correlation ID and idempotency key;
- policy version and decision reference;
- issue time, expiry, and audience;
- approval evidence where policy requires it.

The caller must not be allowed to assert its own trusted principal, tenant membership, policy decision, or OMEGA authority. These values must be derived or verified server-side.

Audit records must preserve both the initiating principal and the service authority (OMEGA), plus target, action, decision, policy version, correlation ID, timestamp, and outcome. State mutation and audit append must be atomic.

## 3. API authorization gate

The current PR #59 middleware checks static bearer tokens only when at least one configured token exists. This leaves control endpoints without that middleware check when both token variables are absent.

Acceptance requirements:
1. Every privileged control route is protected by authenticated identity and explicit role/policy authorization in every configuration.
2. Missing authentication configuration fails closed for non-loopback or externally reachable deployments.
3. Read-only credentials cannot invoke any mutation route.
4. A valid authenticated user without the required role is denied.
5. Health/readiness endpoints expose no secrets or sensitive tenant data.
6. Reverse-proxy and bind-address configuration cannot silently disable authorization.

Tests must cover absent tokens, invalid credentials, read-only credentials, valid admin, valid non-admin, expired/revoked sessions, and tenant mismatch.

## 4. Agent fleet and task lifecycle

The 40-agent registry is declarative metadata, not 40 running agents. Runtime execution must remain opt-in and handler-injected.

Required durable lifecycle:
- submitted -> queued -> leased -> running -> succeeded/failed/cancelled/expired;
- bounded global and per-tenant concurrency and queue quotas;
- lease expiry, heartbeat, fencing token, retry policy and idempotency;
- explicit cancellation and timeout;
- restart recovery without duplicate side effects;
- immutable task ownership and actor/tenant attribution;
- dead-letter state and operator-visible failure reason.

Agent-01 coordinates specialist tasks under OMEGA. Agent-01 is not an independent root authority and cannot override policy or approvals. No agent may self-assign privileges or bypass the enforcement layer.

## 5. Service readiness and recovery

Each service must publish a typed probe with distinct states: supported, healthy, degraded, unavailable, and unverified. Registration or object construction is not a health probe.

OMEGA must:
- aggregate service health without upgrading unknown states to healthy;
- track dependency graph and startup/shutdown ordering;
- detect stale workers and expired leases;
- apply bounded retries with backoff and circuit breaking;
- preserve fail-closed behaviour when policy, audit, identity, or approval dependencies fail;
- expose recovery actions as auditable commands;
- never restore revoked permissions from backups or snapshots.

## 6. Required security and consistency tests

- Every mutation denied without a verified principal.
- Every mutation denied when policy decision is absent, stale, expired, or for another audience/resource/action.
- Tenant A cannot inspect or mutate Tenant B resources by changing path/body identifiers.
- Read-only identity cannot mutate.
- OMEGA cannot enable, disable, unregister, or grant capabilities to itself.
- Direct kernel/plugin mutation paths cannot bypass the policy enforcement point.
- Audit persistence failure rolls back the state mutation.
- Concurrent commands cannot leave in-memory and durable state divergent.
- Duplicate idempotency keys do not repeat side effects.
- Lease fencing rejects a stale worker after reassignment.
- Cancellation/revocation terminates the complete child-process tree where process execution is supported.
- Restart recovery preserves terminal states, revocations, and audit integrity.
- Missing sandbox enforcement reports unverified/unavailable and prevents execution; launcher configuration alone is not proof of isolation.

## 7. Platform support declaration

Termux/PRoot must not be reported as providing Linux namespaces, seccomp, cgroups, or filesystem/network isolation unless each mechanism is detected and independently tested on that exact host. Unsupported enforcement means plugin execution is denied, not silently downgraded.

## 8. Release gate

Do not merge or deploy until:
- API authorization and actor attribution tests pass;
- agent task state is durable and restart-safe;
- service probes and readiness semantics are implemented;
- direct-call bypass and tenant-isolation tests pass;
- host-level sandbox tests pass on each declared supported platform;
- full test, lint, dependency, and migration reports are attached;
- independent security review signs off.

No GitHub Actions are required or authorized by this specification. Local verification evidence must state exact commands, environment, and results.

## 9. Current review disposition

PR #59 provides useful OMEGA supervisory scaffolding, a declarative 40-role registry, and bounded in-memory dispatch. It does not yet satisfy the durable agent lifecycle, universal authenticated command boundary, complete audit attribution, independently enforced policy, or production sandbox requirements.

This file is an acceptance gate, not evidence that these requirements have been implemented or tested.
