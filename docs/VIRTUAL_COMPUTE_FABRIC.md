# WORLDCORE 32x32 virtual compute fabric

## Topology

The fabric defines 32 logical groups with 32 lanes per group: 1,024 stable scheduling identities. A lane ID is a logical address only. It does not create an operating-system process, reserve a CPU core, add RAM, or guarantee simultaneous execution.

## Bounded local execution

VirtualComputeFabric uses a bounded ThreadPoolExecutor. max_workers limits simultaneous Python callables and max_queued limits additional in-flight work. Submissions beyond that combined limit fail fast with FabricFull. Completed tasks release their capacity slot. The fabric accepts trusted in-process callables only and is not a plugin sandbox or security boundary.

Use plan_worker_capacity with the host's currently available memory, not installed/total RAM. The planner reserves memory for the operating system and application, applies a per-worker memory estimate, and caps concurrency by CPU count and a hard limit. Its output is a conservative scheduling limit, not a measured benchmark. Workloads with large model memory footprints must use a much larger per-worker estimate or, preferably, share one model server rather than load one model per worker.

## Android / Termux guidance

On constrained phones, start with one shared llama.cpp server and one active inference request. Keep the 1,024 logical lanes as queued/routed work identities. Use small bounded concurrency for lightweight CPU tasks, and increase only after observing memory pressure, thermal throttling, latency and process stability. Swap is not equivalent to physical RAM and should not be counted as inference memory.

The local llama.cpp server is an independent process. This fabric does not start it, download models, enable subprocess support, or bypass model/runtime security. Provider integration must remain explicit and local-first.

## Minimal use

```python
from worldcore.compute import VirtualComputeFabric, plan_worker_capacity

workers = plan_worker_capacity(available_memory_bytes=800 * 1024 * 1024)
fabric = VirtualComputeFabric(max_workers=workers, max_queued=workers * 2)
try:
    result = fabric.submit(sum, [1, 2, 3]).result(timeout=5)
finally:
    fabric.shutdown()
```

## Validation

Run the focused suite manually in the local development environment:

```bash
pytest -q tests/test_virtual_compute_fabric.py
ruff check worldcore/compute tests/test_virtual_compute_fabric.py
```

No GitHub Actions workflow is required or triggered by this component.
