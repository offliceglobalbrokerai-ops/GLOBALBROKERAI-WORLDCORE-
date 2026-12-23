# Agent Fleet X – 40 specialist roles

This repository contains a declarative registry for 40 specialist agent roles.
OMEGA remains the security and authority boundary; Agent 01 coordinates work;
Agent 40 independently audits evidence.

## Runtime status and limits

- Registration of a role is not the same as a running AI agent.
- The dispatcher in `worldcore.agents.AgentFleet` is an in-memory task queue.
- A host must explicitly register an asynchronous handler for an agent before
  that agent can execute tasks.
- No model provider, API key, network call, arbitrary shell execution, or
  autonomous repository write is enabled by this registry.
- Tasks and queue state are currently in memory; durable persistence, restart
  recovery, authenticated API routes, and OMEGA-mediated authorization remain
  integration work.
- `max_concurrency` bounds dispatcher work. It does not create model capacity.
  The default is four concurrent handlers.

## Quick start

```python
from worldcore.agents import AgentFleet

fleet = AgentFleet(max_concurrency=4)

async def review_handler(task, agent):
    # Connect a separately approved implementation here.
    return {"agent_id": agent.agent_id, "reviewed_objective": task.objective}

fleet.register_handler("agent-15", review_handler)

async def main():
    await fleet.submit("review-001", "agent-15", "Review the local test report")
    return await fleet.run_pending()

# Run main() from your application's existing asyncio event loop.
```

The example handler is an adapter boundary, not a built-in AI model. Production
integration must add durable task storage, OMEGA authorization/audit, quotas,
timeouts, cancellation, tenant isolation, secret management and independent
tests before enabling external or autonomous workers.

## Roles

The canonical role descriptions and instructions are in `worldcore/agents.py`
and are exposed by `list_agents()`.
