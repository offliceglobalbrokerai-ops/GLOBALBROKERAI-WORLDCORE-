# Intelligence Core Execution Contract

**ID:** META-INTEL-EXEC-001  
**Version:** 1.0.0  
**Status:** Proposed orchestration contract

## 1. Purpose

Define a safe bridge from user intent to registered platform capabilities. Intelligence Core plans and coordinates; it does not bypass the kernel, authorization policy or domain boundaries.

## 2. Execution lifecycle

RECEIVED -> VALIDATED -> CONTEXT_RESOLVED -> CLASSIFIED -> PLANNED -> AUTHORIZED -> QUEUED -> RUNNING -> VERIFYING -> COMPLETED.

Additional states: NEEDS_CLARIFICATION, WAITING_FOR_APPROVAL, PARTIALLY_COMPLETED, PAUSED, CANCELLED, FAILED, EXPIRED.

State transitions must be explicit and persisted by the future task service. The sequence is a target design, not current kernel behavior.

## 3. Request contract

```json
{
  "schema": "worldcore.intelligence.request.v1",
  "request_id": "opaque-id",
  "correlation_id": "opaque-id",
  "actor_context_ref": "server-resolved-context",
  "intent": {
    "goal": "Find and compare suitable suppliers",
    "locale": "cs-CZ"
  },
  "constraints": {
    "budget": null,
    "deadline": null,
    "allowed_domains": ["marketplace"]
  },
  "execution_preferences": {
    "mode": "assisted",
    "require_confirmation_for_external_actions": true
  }
}
```

The client must not be trusted to assert actor identity, tenant membership or permission scope.

## 4. Plan contract

A plan contains:
- plan_id and request_id;
- ordered or dependency-linked steps;
- capability identifier per step;
- typed input reference;
- required authorization scopes;
- expected output schema;
- risk and approval classification;
- timeout, retry and cost budget;
- compensation or recovery strategy where relevant.

Plans are data, not executable code. Every step is resolved through an allowlisted capability registry.

## 5. Capability invocation

Before invoking a capability:
1. validate its manifest and active lifecycle;
2. resolve the actor/tenant/workspace context;
3. authorize the exact action and resource;
4. check entitlement and usage budget;
5. validate input schema and size;
6. enforce timeout and concurrency;
7. record start/audit reference;
8. invoke through a typed adapter;
9. validate output and side effects;
10. record completion or typed failure.

## 6. Model use

The model may interpret intent, propose plans and draft content. It must not be the source of authorization truth. Model-generated tool names, URLs, SQL, shell commands or arbitrary code are not executable without independent validation and allowlisting.

Provider routing must account for data classification, user policy, cost ceiling, latency and availability. Restricted data must not be sent to a provider unless policy explicitly permits it.

## 7. Multi-agent orchestration

Agents receive narrowly scoped tasks and references rather than unrestricted access to the entire conversation or tenant. Agent outputs are untrusted until evaluated. Agents cannot elevate their own permissions or approve their own high-impact actions.

Conflicting agent conclusions are resolved using source quality, evidence, uncertainty and domain policy, not simple majority voting.

## 8. Cancellation and partial completion

Cancellation is cooperative and must stop future steps where possible. It cannot reverse an already committed external action automatically. Return a partial result with completed, failed, skipped and pending steps.

## 9. Cost and abuse controls

Each request and step has limits for:
- wall-clock duration;
- model tokens or provider units;
- tool calls;
- concurrency;
- retries;
- payload size;
- external spend.

Budget exhaustion produces a typed RESOURCE_LIMIT result and does not silently continue with a paid provider.

## 10. Acceptance criteria

- Unknown capability cannot be invoked.
- Authorization is rechecked at execution time.
- Model output cannot directly grant permissions.
- External side effects require the relevant approval.
- Every step has correlation and audit references.
- Timeout, cancellation and budget exhaustion are deterministic.
- Partial completion is represented accurately.
