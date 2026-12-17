# Kernel Integration Specification

**ID:** META-KERNEL-INT-001  
**Version:** 1.0.0  
**Status:** Proposed integration contract, grounded in current repository inspection

## 1. Purpose

Define how the existing kernel foundation connects to the wider WORLD CORE without replacing working code or overstating current guarantees.

## 2. Current repository baseline

The inspected branch contains:
- `worldcore/kernel/runtime.py`: Kernel façade coordinating registry, capability policy, event bus, SQLite store and worker supervisor;
- `worldcore/kernel/registry.py`: metadata-only module registry with dependency-aware enable/disable;
- `worldcore/kernel/capabilities.py`: thread-safe module-level capability grants, deny by default;
- `worldcore/kernel/events.py`: in-process event publication abstraction;
- `worldcore/kernel/store.py`: SQLite persistence for module metadata, grants, events, plugin manifests and schema migration version;
- `worldcore/runtime/plugin_runtime.py`: lifecycle management for explicitly supplied trusted in-process module objects;
- `worldcore/runtime/worker_supervisor.py`: bounded, pull-driven process supervision with health checks and capped restart backoff.

This is a repository inspection, not a test execution or security certification.

## 3. Current guarantees and boundaries

### Present in inspected code
- Module registration validates identifiers and versions.
- Dependencies must already be registered.
- Enable/disable operations consider dependency state.
- Capability grants are explicit and default to denied.
- Kernel metadata, grants and events are persisted in SQLite.
- PluginRuntime checks registration, enabled state, version and `runtime.start` before invoking a trusted module object.
- WorkerSupervisor bounds worker count and restart attempts.
- Worker monitoring is explicitly pull-driven through `check_workers()`.

### Not established by the current implementation
- A tenant-aware user authorization system for every domain operation.
- OS-level isolation for in-process plugin code.
- Persistent ownership mapping for running workers across host restarts.
- Durable distributed event delivery or exactly-once processing.
- A complete distributed component registry or signed package marketplace.
- Full Intelligence Core request planning and tool execution.
- Production readiness, regulatory compliance or tested disaster recovery.

## 4. Target integration topology

```text
HTTP/API Adapter
      |
Identity + Tenant Context
      |
Authorization + Entitlement Decision
      |
Intelligence Request Gateway
      |
Planner / Policy Gate
      |
Capability Router
      |
Kernel Registry ---- Component Manifest
      |
Execution Adapter
   |             |
Trusted Module   Supervised Worker
   |             |
Domain Service / Provider Adapter
      |
Result Validator
      |
Audit + Usage + Event Record
      |
Response Composer
```

The diagram represents intended boundaries. It does not imply these adapters currently exist.

## 5. Kernel responsibilities

Kernel owns:
- module metadata and lifecycle state;
- explicit module capability grants;
- lifecycle coordination;
- persistence of kernel records;
- event publication abstraction;
- worker supervision integration.

Kernel does not own:
- business rules for marketplace, learning or finance;
- user-facing subscription policy;
- provider API credentials;
- arbitrary plugin archive loading;
- model reasoning or autonomous decisions;
- tenant membership policy unless a future integration explicitly adds it.

## 6. Integration adapter requirements

Every adapter must:
- have a stable identifier and version;
- declare input and output schemas;
- declare required capabilities;
- validate context and payload;
- define timeout, cancellation and retry behavior;
- emit structured audit references;
- return typed errors;
- avoid direct writes to another domain's private storage.

## 7. Failure containment

If a capability is unavailable, the router returns a typed unavailable result. If authorization fails, execution does not start. If a worker becomes unhealthy, the supervisor reports the outcome and the caller must decide whether to retry, pause or fail the task. Restarting a worker does not prove that a previously running business operation is safe to replay.

## 8. Compatibility strategy

Add new interfaces behind adapters. Keep existing public method behavior stable unless a separately reviewed migration is approved. Any change to persistence schema must use the existing migration discipline and include rollback considerations.

## 9. Acceptance criteria

- Architecture maps every integration edge to an existing or explicitly proposed interface.
- No domain bypasses the authorization gateway for protected operations.
- Kernel remains metadata/lifecycle authority, not a general-purpose business database.
- Failed or denied operations leave no unintended external side effect.
- Existing kernel tests remain compatible after implementation changes.
- Documentation accurately distinguishes present code from future design.
