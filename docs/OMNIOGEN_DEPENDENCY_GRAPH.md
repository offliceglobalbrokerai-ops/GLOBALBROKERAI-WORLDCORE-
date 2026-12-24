# OMNIOGEN Dependency Graph

## Purpose

Impact Preview can evaluate a bounded, caller-supplied directed dependency graph before an action is approved. The graph is part of the exact ImpactPlan context and therefore part of the plan hash. It is not an automatically discovered inventory of deployed services.

## Input format

Pass the graph under `context.dependency_graph`:

```json
{
  "nodes": [
    {"id": "api", "label": "API", "kind": "module", "criticality": "high"},
    {"id": "billing", "label": "Billing", "kind": "service", "criticality": "critical"},
    {"id": "ledger", "label": "Ledger", "kind": "data", "criticality": "critical"}
  ],
  "edges": [
    {"source": "api", "target": "billing", "relation": "calls"},
    {"source": "billing", "target": "ledger", "relation": "writes"}
  ]
}
```

`source -> target` describes the direction in which a change may propagate. The requested `target` must match one node ID or one unique node label. A supplied graph with a missing target is blocked.

## Limits and policy

- Maximum 100 nodes and 300 edges.
- Node kinds: service, module, plugin, data, external, workflow.
- Criticality: low, medium, high, critical.
- Relations: depends_on, calls, reads, writes, publishes_to.
- Invalid nodes or edges fail closed.
- Upstream and transitive downstream nodes are traversed without repeating nodes.
- Critical downstream dependencies increase risk and require human approval through the existing Impact Preview policy.
- Five or more downstream nodes add a wide-blast-radius risk factor.
- Cycles are reported and increase risk; the graph is not silently treated as a valid acyclic execution order.
- Graph data is included in the exact plan hash. The existing preview history endpoint continues to expose metadata only.

## Current limitations

The graph is supplied by the caller. It is not yet reconciled with a live kernel/plugin/service inventory, runtime telemetry, data lineage, or measured production impact. A graph is evidence of the declared topology, not proof that the topology is complete or currently deployed.