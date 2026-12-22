# AI CORE ONE — local compute integration

## Purpose

AI CORE ONE provides an optional local scheduler with a 32 × 32 logical topology (1,024 logical slot identifiers). Logical slots are scheduling identities, not physical CPU/GPU cores, operating-system processes, or reserved hardware.

The integration is additive. The existing AIOrchestrator continues to use VirtualComputeFabric; applications may import and construct AICoreOne when they explicitly need virtual-node scheduling. Importing the package does not start a worker pool or background service.

## Resource controls

- Device profiling uses cgroup limits when available and falls back to physical-memory detection. It deliberately excludes swap and Android extended RAM.
- A single shared ThreadPoolExecutor enforces the controller worker ceiling across all local virtual nodes.
- Global, per-node pending and per-node active semaphores bound admitted work.
- The scheduler rejects submissions when the configured capacity is exhausted.
- Runtime worker limits can be reduced without terminating already-running tasks.

## Capability and task boundary

A virtual node must declare capabilities. Trusted in-process code must be registered for each capability before it can receive work. A task payload is a mapping of data; the scheduler does not interpret it as Python source or execute client-supplied code. The handler itself is trusted application code and is not isolated by an OS sandbox.

Task receipts identify a task, node, logical lane and capability. Cancellation applies to queued futures; already-running handlers must implement their own cooperative stop policy. Node removal stops new scheduling to that node and can cancel its queued work.


## Kernel resource accounting integration

AI CORE ONE can optionally receive an existing `ResourceManager`. The caller must
first configure an explicit `ai.core_one` module quota for the same tenant ID.
Each admitted task reserves the configured CPU-unit and memory-MB estimates; the
reservation is released on completion, cancellation of queued work, or executor
submission failure. Quota denial rejects admission and releases scheduler slots.

```python
from worldcore.ai import AICoreOne
from worldcore.kernel import ResourceManager

resources = ResourceManager(cpu_units=32, memory_mb=2048)
resources.set_module_limits(
    "ai.core_one", tenant_id="local-account", cpu_units=4, memory_mb=512
)
core = AICoreOne(
    max_workers=4,
    resource_manager=resources,
    resource_tenant_id="local-account",
    resource_cpu_units_per_task=1,
    resource_memory_mb_per_task=128,
)
```

These reservations are accounting estimates only. They do not enforce OS CPU or
memory limits, and they do not prove that the configured memory estimate equals
actual process usage. The caller owns the resource manager and core lifecycle.
The default AI CORE ONE constructor remains independent of the kernel resource
manager unless one is explicitly injected.

## Adaptive batching

AdaptiveComputeAccelerator groups independent input items into bounded batches, tracks observed throughput by workload class and restores original chunk order in its result. CPU workloads use conservative single-item batches because Python threads do not guarantee CPU parallel speedup under the GIL. Large payloads reduce batch size.

## Remote compute boundary

The scheduler has an interface for an explicitly paired remote client, but this integration does not ship, activate or register a remote worker. The remote-worker protocol, mutual-TLS identity, replay protection, registry lifecycle and operator enrollment require a separate security review and integration milestone. No remote network traffic is initiated by this component.

## Usage

```python
from worldcore.ai import AICoreOne, detect_device_profile

profile = detect_device_profile()
core = AICoreOne(profile=profile, max_pending=max(2, profile.max_workers * 2))
node = core.create_virtual_node(
    host_id="local",
    capabilities=("sha256",),
    max_workers=profile.max_workers,
)
core.register_handler(
    node.node_id,
    "sha256",
    lambda payload: __import__("hashlib").sha256(payload["data"]).hexdigest(),
)
receipt, future = core.submit("sha256", {"data": b"local data"}, node_id=node.node_id)
result = future.result(timeout=10)
core.shutdown()
```

The example handler is trusted local code. Do not register arbitrary user-provided callables. Applications must close the core during their own lifecycle.


## WORLDCORE application lifecycle

`create_app()` now constructs one local AI CORE ONE instance and one in-memory
kernel `ResourceManager`, configures an explicit local-account quota, and stores
them as `application.state.ai_core_one` and
`application.state.ai_resource_manager`. The scheduler has no registered task
handlers at startup, so it cannot perform AI or external-provider work merely
because the API application was created. Its shared executor is closed by the
application shutdown hook. Applications embedding WORLDCORE must use the normal
FastAPI shutdown lifecycle to release it.

## Verification

Focused tests are in tests/test_ai_core_one.py and tests/test_compute_accelerator.py. Run them locally with:

```bash
pytest -q tests/test_ai_core_one.py tests/test_compute_accelerator.py
ruff check worldcore/ai/core_one.py worldcore/ai/compute_accelerator.py tests/test_ai_core_one.py tests/test_compute_accelerator.py
```

These tests have been ported but were not executed as part of this GitHub-only change. No GitHub Actions workflow is required or enabled.
