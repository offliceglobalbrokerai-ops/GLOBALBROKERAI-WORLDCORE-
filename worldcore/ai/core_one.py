"""AI CORE ONE: 32x32 logical compute fabric with virtual worker nodes.

This layer creates virtual nodes and schedules work across local handlers or
explicitly paired remote worker clients. A logical node is not a new physical
CPU/GPU; remote workers contribute only the capacity of their enrolled hosts.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import BoundedSemaphore, Lock
from time import monotonic
from typing import Any, Callable, Mapping
from uuid import uuid4


LANE_COUNT = 32
SUBLANE_COUNT = 32
LOGICAL_SLOT_COUNT = LANE_COUNT * SUBLANE_COUNT


class AICoreOneError(RuntimeError):
    """Base error for AI CORE ONE."""


class CapacityError(AICoreOneError):
    """The bounded compute fabric has no free capacity."""


class NodeNotFound(AICoreOneError):
    """A requested virtual node is not registered."""


class CoreClosed(AICoreOneError):
    """The compute fabric has been shut down."""


class CapabilityDenied(AICoreOneError):
    """A node has not explicitly registered the requested task handler."""


@dataclass(frozen=True)
class DeviceProfile:
    cpu_count: int
    memory_bytes: int | None
    max_workers: int
    profile_name: str
    memory_source: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "cpu_count": self.cpu_count,
            "memory_bytes": self.memory_bytes,
            "max_workers": self.max_workers,
            "profile_name": self.profile_name,
            "memory_source": self.memory_source,
        }


def _physical_memory_limit() -> tuple[int | None, str]:
    """Read physical/container memory; swap and Android extended RAM are excluded."""
    for path, source in (
        ("/sys/fs/cgroup/memory.max", "cgroup_v2"),
        ("/sys/fs/cgroup/memory/memory.limit_in_bytes", "cgroup_v1"),
    ):
        try:
            with open(path, encoding="ascii") as stream:
                raw = stream.read().strip()
            if raw == "max":
                continue
            value = int(raw)
            if 0 < value < (1 << 60):
                return value, source
        except (OSError, ValueError):
            continue
    try:
        import os

        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and page_size > 0:
            return int(pages * page_size), "physical_memory"
    except (OSError, ValueError, AttributeError):
        pass
    return None, "unknown"


def detect_device_profile(
    *, memory_bytes: int | None = None, cpu_count: int | None = None
) -> DeviceProfile:
    """Choose a conservative local worker limit from available physical resources."""
    import os

    if cpu_count is not None and (
        isinstance(cpu_count, bool) or not isinstance(cpu_count, int) or cpu_count < 1
    ):
        raise ValueError("cpu_count must be a positive integer")
    if memory_bytes is not None and (
        isinstance(memory_bytes, bool) or not isinstance(memory_bytes, int) or memory_bytes < 1
    ):
        raise ValueError("memory_bytes must be a positive integer")
    cpus = cpu_count if cpu_count is not None else max(1, os.cpu_count() or 1)
    source = "override" if memory_bytes is not None else "detected"
    memory = memory_bytes
    if memory is None:
        memory, source = _physical_memory_limit()
    gib = 1 << 30
    if memory is None:
        workers, name = min(2, cpus), "unknown_conservative"
    elif memory < 6 * gib:
        workers, name = min(2, cpus), "mobile_or_tablet"
    elif memory < 12 * gib:
        workers, name = min(4, cpus), "entry_notebook"
    elif memory < 24 * gib:
        workers, name = min(8, cpus), "workstation"
    else:
        workers, name = min(16, cpus, max(1, memory // (2 * gib))), "high_performance"
    return DeviceProfile(cpus, memory, max(1, int(workers)), name, source)


@dataclass(frozen=True)
class VirtualNode:
    node_id: str
    host_id: str
    capabilities: tuple[str, ...]
    max_workers: int
    max_pending: int
    created_at: float


@dataclass(frozen=True)
class TaskReceipt:
    task_id: str
    node_id: str
    lane: int
    sublane: int
    capability: str


@dataclass
class _NodeRuntime:
    descriptor: VirtualNode
    handlers: dict[str, Callable[[Mapping[str, Any]], Any]] = field(default_factory=dict)
    executor: ThreadPoolExecutor | None = None
    slots: BoundedSemaphore | None = None
    active_slots: BoundedSemaphore | None = None
    pending: int = 0
    remote_client: Any = None
    remote_host: str | None = None
    remote_port: int | None = None
    closed: bool = False


class AICoreOne:
    """Creates virtual compute nodes and schedules work over 1,024 logical slots.

    Virtual nodes are software scheduling environments. Local handlers share
    one bounded controller pool; remote nodes use an explicitly configured
    mutual-TLS RemoteWorkerClient. A configured remote client is not proof of
    live reachability. Task payloads are data, never executable code.
    """

    def __init__(
        self,
        *,
        profile: DeviceProfile | None = None,
        max_workers: int | None = None,
        max_pending: int = 64,
        create_local_node: bool = True,
        resource_manager: Any | None = None,
        resource_tenant_id: str = "default",
        resource_cpu_units_per_task: int = 1,
        resource_memory_mb_per_task: int = 64,
    ) -> None:
        self.profile = profile or detect_device_profile()
        workers = self.profile.max_workers if max_workers is None else max_workers
        if isinstance(workers, bool) or not isinstance(workers, int) or workers < 1:
            raise ValueError("max_workers must be a positive integer")
        if isinstance(max_pending, bool) or not isinstance(max_pending, int) or max_pending < workers:
            raise ValueError("max_pending must be an integer >= max_workers")
        if resource_manager is not None:
            if not callable(getattr(resource_manager, "reserve", None)) or not callable(
                getattr(resource_manager, "release", None)
            ):
                raise TypeError("resource_manager must provide reserve() and release()")
            if (
                not isinstance(resource_tenant_id, str)
                or not resource_tenant_id
                or resource_tenant_id != resource_tenant_id.strip()
                or len(resource_tenant_id) > 128
            ):
                raise ValueError("resource_tenant_id must be a non-empty identifier")
        for value, name in (
            (resource_cpu_units_per_task, "resource_cpu_units_per_task"),
            (resource_memory_mb_per_task, "resource_memory_mb_per_task"),
        ):
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        self.max_workers = workers
        self.runtime_worker_limit = workers
        self._resource_manager = resource_manager
        self._resource_tenant_id = resource_tenant_id
        self._resource_cpu_units_per_task = resource_cpu_units_per_task
        self._resource_memory_mb_per_task = resource_memory_mb_per_task
        self._resource_reservations: dict[str, str] = {}
        self._reserved_global_workers = 0
        self.max_pending = max_pending
        self._global_slots = BoundedSemaphore(max_pending)
        # One shared executor prevents virtual nodes from multiplying local
        # threads beyond the controller's measured/approved worker ceiling.
        self._executor = ThreadPoolExecutor(
            max_workers=workers, thread_name_prefix="ai-core-one"
        )
        self._lock = Lock()
        self._nodes: dict[str, _NodeRuntime] = {}
        self._tasks: dict[str, tuple[TaskReceipt, Future[Any]]] = {}
        self._next_slot = 0
        self._closed = False
        if create_local_node:
            self.create_virtual_node(
                host_id="local",
                capabilities=(),
                max_workers=workers,
                max_pending=max_pending,
            )

    @staticmethod
    def logical_topology() -> dict[str, int]:
        return {
            "lanes": LANE_COUNT,
            "sublanes_per_lane": SUBLANE_COUNT,
            "logical_slots": LOGICAL_SLOT_COUNT,
        }

    def create_virtual_node(
        self,
        *,
        host_id: str,
        capabilities: tuple[str, ...] | list[str],
        max_workers: int = 1,
        max_pending: int | None = None,
        node_id: str | None = None,
    ) -> VirtualNode:
        """Create a virtual node on an explicitly named, locally enrolled host."""
        if not isinstance(host_id, str) or not host_id.strip() or len(host_id) > 128:
            raise ValueError("host_id must be a non-empty string of at most 128 characters")
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or max_workers < 1:
            raise ValueError("max_workers must be a positive integer")
        if max_workers > self.max_workers:
            raise ValueError("virtual node max_workers cannot exceed the controller worker limit")
        pending_limit = max_pending if max_pending is not None else max_workers * 2
        if (isinstance(pending_limit, bool) or not isinstance(pending_limit, int)
                or pending_limit < max_workers):
            raise ValueError("max_pending must be an integer >= max_workers")
        if not isinstance(capabilities, (tuple, list)):
            raise TypeError("capabilities must be a tuple or list of strings")
        if any(
            not isinstance(item, str) or not item or len(item) > 128
            for item in capabilities
        ):
            raise ValueError("capabilities must be non-empty strings of at most 128 characters")
        normalized = tuple(sorted(set(capabilities)))
        with self._lock:
            if self._closed:
                raise CoreClosed("AI CORE ONE is shut down")
            selected_node_id = (
                "vnode-" + uuid4().hex if node_id is None else node_id
            )
            if (not isinstance(selected_node_id, str) or not selected_node_id.strip()
                    or len(selected_node_id) > 128 or selected_node_id in self._nodes):
                raise ValueError("node_id must be unique and contain 1 to 128 characters")
            descriptor = VirtualNode(
                node_id=selected_node_id,
                host_id=host_id,
                capabilities=normalized,
                max_workers=max_workers,
                max_pending=pending_limit,
                created_at=monotonic(),
            )
            self._nodes[selected_node_id] = _NodeRuntime(
                descriptor=descriptor,
                executor=self._executor,
                slots=BoundedSemaphore(pending_limit),
                active_slots=BoundedSemaphore(max_workers),
            )
            return descriptor

    def register_handler(
        self,
        node_id: str,
        capability: str,
        handler: Callable[[Mapping[str, Any]], Any],
    ) -> None:
        """Grant one node one explicit task capability by registering trusted code."""
        if not callable(handler):
            raise TypeError("handler must be callable")
        if not isinstance(capability, str) or not capability.strip():
            raise ValueError("capability must be a non-empty string")
        with self._lock:
            if self._closed:
                raise CoreClosed("AI CORE ONE is shut down")
            node = self._nodes.get(node_id)
            if node is None:
                raise NodeNotFound(node_id)
            if capability not in node.descriptor.capabilities:
                raise CapabilityDenied(
                    f"node {node_id} did not declare capability {capability!r}"
                )
            if capability in node.handlers:
                raise ValueError(f"handler already registered for {capability!r}")
            node.handlers[capability] = handler

    def register_remote_worker(
        self, node_id: str, client: Any, *, host: str, port: int
    ) -> None:
        """Attach an explicitly paired mutual-TLS RemoteWorkerClient to a virtual node."""
        if not callable(getattr(client, "execute", None)):
            raise TypeError("client must provide an async execute method")
        if getattr(client, "node_id", None) != node_id:
            raise ValueError("remote client identity must match the virtual node_id")
        if not isinstance(host, str) or not host.strip():
            raise ValueError("remote host must be a non-empty string")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValueError("remote port must be between 1 and 65535")
        with self._lock:
            if self._closed:
                raise CoreClosed("AI CORE ONE is shut down")
            node = self._nodes.get(node_id)
            if node is None:
                raise NodeNotFound(node_id)
            if node.handlers or node.remote_client is not None:
                raise ValueError("node already has an execution provider")
            node.remote_client = client
            node.remote_host = host
            node.remote_port = port

    def submit(
        self, capability: str, payload: Mapping[str, Any], *, node_id: str | None = None
    ) -> tuple[TaskReceipt, Future[Any]]:
        """Schedule one typed task on an eligible enrolled virtual node."""
        if not isinstance(capability, str) or not capability.strip():
            raise ValueError("capability must be a non-empty string")
        if not isinstance(payload, Mapping):
            raise TypeError("payload must be a mapping")
        with self._lock:
            if self._closed:
                raise CoreClosed("AI CORE ONE is shut down")
            candidates = [
                node for node in self._nodes.values()
                if not node.closed
                and (
                    capability in node.handlers
                    or (
                        node.remote_client is not None
                        and capability in node.descriptor.capabilities
                    )
                )
                and (node_id is None or node.descriptor.node_id == node_id)
            ]
            if not candidates:
                if node_id is not None and node_id not in self._nodes:
                    raise NodeNotFound(node_id)
                raise CapabilityDenied(f"no enrolled node can run {capability!r}")
            if self._reserved_global_workers >= self.runtime_worker_limit:
                raise CapacityError("runtime resource budget has no free worker slots")
            if not self._global_slots.acquire(blocking=False):
                raise CapacityError("global AI CORE ONE queue capacity reached")

            # Prefer the least-loaded eligible node, but do not let one
            # saturated node hide spare capacity on another enrolled host.
            node = None
            for candidate in sorted(
                candidates, key=lambda item: (item.pending, item.descriptor.node_id)
            ):
                assert candidate.slots is not None
                assert candidate.active_slots is not None
                if not candidate.slots.acquire(blocking=False):
                    continue
                if not candidate.active_slots.acquire(blocking=False):
                    candidate.slots.release()
                    continue
                node = candidate
                break
            if node is None:
                self._global_slots.release()
                raise CapacityError("all eligible virtual nodes are at capacity")

            assert node.slots is not None and node.executor is not None
            assert node.active_slots is not None
            resource_reservation = None
            if self._resource_manager is not None:
                try:
                    resource_reservation = self._resource_manager.reserve(
                        "ai.core_one",
                        tenant_id=self._resource_tenant_id,
                        cpu_units=self._resource_cpu_units_per_task,
                        memory_mb=self._resource_memory_mb_per_task,
                    )
                except BaseException:
                    node.active_slots.release()
                    node.slots.release()
                    self._global_slots.release()
                    raise
            self._reserved_global_workers += 1
            slot = self._next_slot
            self._next_slot = (self._next_slot + 1) % LOGICAL_SLOT_COUNT
            lane, sublane = divmod(slot, SUBLANE_COUNT)
            task_id = uuid4().hex
            receipt = TaskReceipt(task_id, node.descriptor.node_id, lane, sublane, capability)
            node.pending += 1
            if node.remote_client is not None:
                remote_client = node.remote_client
                remote_host = node.remote_host
                remote_port = node.remote_port

                def handler(data: Mapping[str, Any]) -> Any:
                    return asyncio.run(
                        remote_client.execute(remote_host, remote_port, capability, data)
                    )
            else:
                handler = node.handlers[capability]
            try:
                future = node.executor.submit(handler, dict(payload))
            except BaseException:
                node.pending -= 1
                self._reserved_global_workers = max(0, self._reserved_global_workers - 1)
                if resource_reservation is not None:
                    self._resource_manager.release(resource_reservation.reservation_id)
                node.active_slots.release()
                node.slots.release()
                self._global_slots.release()
                raise
            self._tasks[task_id] = (receipt, future)
            if resource_reservation is not None:
                self._resource_reservations[task_id] = resource_reservation.reservation_id

        def finished(done: Future[Any]) -> None:
            with self._lock:
                current = self._tasks.pop(task_id, None)
                reservation_id = self._resource_reservations.pop(task_id, None)
                if current is not None:
                    node.pending = max(0, node.pending - 1)
                    self._reserved_global_workers = max(
                        0, self._reserved_global_workers - 1
                    )
            if reservation_id is not None:
                self._resource_manager.release(reservation_id)
            node.active_slots.release()
            node.slots.release()
            self._global_slots.release()

        # Register outside the lock: add_done_callback may run immediately if
        # the worker completed before callback registration.
        future.add_done_callback(finished)
        return receipt, future

    def set_runtime_worker_limit(self, limit: int) -> None:
        """Apply a live admission limit without killing already-running work."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= self.max_workers:
            raise ValueError("runtime worker limit must be between 1 and max_workers")
        with self._lock:
            if self._closed:
                raise CoreClosed("AI CORE ONE is shut down")
            self.runtime_worker_limit = limit

    def cancel(self, task_id: str) -> bool:
        """Cancel queued work; running handlers must cooperate with their own stop policy."""
        # Future.cancel() invokes done callbacks synchronously. Never call it
        # while holding _lock because the completion callback acquires _lock.
        with self._lock:
            task = self._tasks.get(task_id)
            future = task[1] if task is not None else None
        return future.cancel() if future is not None else False

    def remove_virtual_node(self, node_id: str, *, cancel_pending: bool = True) -> bool:
        """Remove a node from scheduling and shut down its local worker pool."""
        with self._lock:
            node = self._nodes.pop(node_id, None)
            if node is None:
                return False
            node.closed = True
        # All virtual nodes share the controller's bounded executor. Removing
        # one node only cancels its own queued futures, never the whole fabric.
        if cancel_pending:
            with self._lock:
                node_tasks = [
                    future for receipt, future in self._tasks.values()
                    if receipt.node_id == node_id
                ]
            for future in node_tasks:
                future.cancel()
        return True

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            nodes = tuple(self._nodes.values())
            tasks = tuple(self._tasks.values())
            closed = self._closed
            next_slot = self._next_slot
            reserved_global_workers = self._reserved_global_workers
            active_resource_reservations = len(self._resource_reservations)
            runtime_worker_limit = self.runtime_worker_limit
        return {
            "topology": self.logical_topology(),
            "device_profile": self.profile.as_dict(),
            "max_workers": self.max_workers,
            "runtime_worker_limit": runtime_worker_limit,
            "reserved_global_workers": reserved_global_workers,
            "max_pending": self.max_pending,
            "resource_accounting_enabled": self._resource_manager is not None,
            "resource_tenant_id": (
                self._resource_tenant_id if self._resource_manager is not None else None
            ),
            "active_resource_reservations": active_resource_reservations,
            "resource_enforcement": "accounting_only_not_os_enforced",
            "virtual_node_count": len(nodes),
            "enrolled_host_ids": sorted({n.descriptor.host_id for n in nodes}),
            "pending_tasks": len(tasks),
            "running_tasks": sum(1 for _, future in tasks if future.running()),
            "nodes": [
                {
                    "node_id": n.descriptor.node_id,
                    "host_id": n.descriptor.host_id,
                    "capabilities": list(n.descriptor.capabilities),
                    "max_workers": n.descriptor.max_workers,
                    "max_pending": n.descriptor.max_pending,
                    "pending": n.pending,
                    "registered_capabilities": sorted(n.handlers),
                    "closed": n.closed,
                }
                for n in nodes
            ],
            "next_logical_slot": next_slot,
            "closed": closed,
            "execution_mode": (
                "hybrid_local_and_remote_workers"
                if any(node.remote_client is not None for node in nodes)
                else "local_virtual_nodes_trusted_handlers"
            ),
            "remote_worker_clients_configured": any(
                node.remote_client is not None for node in nodes
            ),
            "arbitrary_payload_code_execution": False,
            "physical_compute_created": False,
        }

    def shutdown(self, *, wait: bool = True, cancel_pending: bool = True) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            nodes = tuple(self._nodes.values())
            for node in nodes:
                node.closed = True
        self._executor.shutdown(wait=wait, cancel_futures=cancel_pending)
