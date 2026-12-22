import threading

import pytest

from worldcore.ai.core_one import (
    AICoreOne,
    CapabilityDenied,
    CapacityError,
    LOGICAL_SLOT_COUNT,
    detect_device_profile,
)


def test_topology_has_1024_logical_slots_not_physical_cores():
    assert LOGICAL_SLOT_COUNT == 1024
    assert AICoreOne.logical_topology() == {
        "lanes": 32, "sublanes_per_lane": 32, "logical_slots": 1024
    }


@pytest.mark.parametrize(
    ("memory", "expected_workers", "profile"),
    [
        (4 * (1 << 30), 2, "mobile_or_tablet"),
        (8 * (1 << 30), 4, "entry_notebook"),
        (16 * (1 << 30), 8, "workstation"),
        (32 * (1 << 30), 12, "high_performance"),
    ],
)
def test_device_profile_respects_physical_memory_and_cpu_caps(memory, expected_workers, profile):
    result = detect_device_profile(memory_bytes=memory, cpu_count=12)
    assert result.max_workers == expected_workers
    assert result.profile_name == profile


def test_virtual_node_runs_only_registered_capability():
    core = AICoreOne(max_workers=1, max_pending=2)
    node = core.create_virtual_node(
        host_id="desktop-a", capabilities=("hash",), max_workers=1, max_pending=2
    )
    core.register_handler(node.node_id, "hash", lambda data: data["value"] * 2)
    receipt, future = core.submit("hash", {"value": 21}, node_id=node.node_id)
    assert future.result(timeout=2) == 42
    assert receipt.node_id == node.node_id
    assert 0 <= receipt.lane < 32
    assert 0 <= receipt.sublane < 32
    core.shutdown()


def test_unregistered_capability_is_rejected():
    core = AICoreOne()
    with pytest.raises(CapabilityDenied):
        core.submit("arbitrary-code", {"source": "not executed"})
    core.shutdown()


def test_node_queue_capacity_is_bounded():
    core = AICoreOne(max_workers=1, max_pending=3)
    node = core.create_virtual_node(
        host_id="local-test", capabilities=("wait",), max_workers=1, max_pending=1
    )
    started = threading.Event()
    release = threading.Event()

    def blocked(_payload):
        started.set()
        release.wait(timeout=2)
        return "finished"

    core.register_handler(node.node_id, "wait", blocked)
    _, first = core.submit("wait", {}, node_id=node.node_id)
    assert started.wait(timeout=2)
    with pytest.raises(CapacityError):
        core.submit("wait", {}, node_id=node.node_id)
    release.set()
    assert first.result(timeout=2) == "finished"
    core.shutdown()


def test_virtual_node_can_be_removed_from_fabric():
    core = AICoreOne()
    node = core.create_virtual_node(host_id="worker-1", capabilities=())
    assert core.remove_virtual_node(node.node_id)
    assert not core.remove_virtual_node(node.node_id)
    assert core.snapshot()["virtual_node_count"] == 1  # local controller node remains
    core.shutdown()


def test_payload_is_data_and_unconfigured_remote_workers_are_not_claimed():
    core = AICoreOne()
    snapshot = core.snapshot()
    assert snapshot["topology"]["logical_slots"] == 1024
    assert snapshot["remote_worker_clients_configured"] is False
    assert snapshot["arbitrary_payload_code_execution"] is False
    assert snapshot["physical_compute_created"] is False
    core.shutdown()



def test_virtual_nodes_share_the_global_worker_ceiling():
    core = AICoreOne(max_workers=1, max_pending=4)
    first_node = core.create_virtual_node(
        host_id="host-a", capabilities=("hold",), max_workers=1, max_pending=2
    )
    second_node = core.create_virtual_node(
        host_id="host-b", capabilities=("hold",), max_workers=1, max_pending=2
    )
    started = threading.Event()
    release = threading.Event()
    calls = []

    def blocked(payload):
        calls.append(payload["id"])
        started.set()
        release.wait(timeout=2)
        return payload["id"]

    core.register_handler(first_node.node_id, "hold", blocked)
    core.register_handler(second_node.node_id, "hold", blocked)
    _, one = core.submit("hold", {"id": 1}, node_id=first_node.node_id)
    assert started.wait(timeout=2)
    _, two = core.submit("hold", {"id": 2}, node_id=second_node.node_id)
    assert calls == [1]
    release.set()
    assert one.result(timeout=2) == 1
    assert two.result(timeout=2) == 2
    core.shutdown()


def test_remote_worker_client_is_scheduled_through_core_one():
    import asyncio

    class FakeRemoteClient:
        node_id = "remote-node-1"

        async def execute(self, host, port, capability, payload):
            await asyncio.sleep(0)
            return (host, port, capability, payload["number"] + 1)

    core = AICoreOne(max_workers=1, max_pending=2)
    node = core.create_virtual_node(
        host_id="remote-host", node_id="remote-node-1",
        capabilities=("compute",), max_workers=1, max_pending=2,
    )
    core.register_remote_worker(
        node.node_id, FakeRemoteClient(), host="127.0.0.1", port=9443
    )
    receipt, future = core.submit("compute", {"number": 8})
    assert receipt.node_id == node.node_id
    assert future.result(timeout=2) == ("127.0.0.1", 9443, "compute", 9)
    core.shutdown()


def test_cancel_queued_task_does_not_deadlock_completion_callback():
    core = AICoreOne(max_workers=1, max_pending=3)
    first_node = core.create_virtual_node(
        host_id="cancel-host-a", capabilities=("hold",), max_workers=1, max_pending=3
    )
    second_node = core.create_virtual_node(
        host_id="cancel-host-b", capabilities=("hold",), max_workers=1, max_pending=3
    )
    started = threading.Event()
    release = threading.Event()

    def blocked(payload):
        if payload["id"] == 1:
            started.set()
            release.wait(timeout=3)
        return payload["id"]

    core.register_handler(first_node.node_id, "hold", blocked)
    core.register_handler(second_node.node_id, "hold", blocked)
    _, first = core.submit("hold", {"id": 1}, node_id=first_node.node_id)
    assert started.wait(timeout=2)
    second_receipt, second = core.submit("hold", {"id": 2}, node_id=second_node.node_id)
    assert core.cancel(second_receipt.task_id) is True
    assert second.cancelled()
    release.set()
    assert first.result(timeout=2) == 1
    core.shutdown()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"memory_bytes": -1},
        {"memory_bytes": True},
        {"cpu_count": 0},
        {"cpu_count": True},
    ],
)
def test_device_profile_rejects_invalid_resource_values(kwargs):
    with pytest.raises(ValueError):
        detect_device_profile(**kwargs)


def test_virtual_node_rejects_capability_string_and_excess_worker_count():
    core = AICoreOne(max_workers=1, max_pending=2)
    with pytest.raises(TypeError, match="tuple or list"):
        core.create_virtual_node(host_id="bad", capabilities="hash")
    with pytest.raises(ValueError, match="controller worker limit"):
        core.create_virtual_node(
            host_id="bad", capabilities=("hash",), max_workers=2
        )
    core.shutdown()


def test_device_profile_rejects_zero_memory():
    with pytest.raises(ValueError, match="positive integer"):
        detect_device_profile(memory_bytes=0)


def test_virtual_node_enforces_its_own_worker_limit():
    core = AICoreOne(max_workers=4, max_pending=8)
    node = core.create_virtual_node(
        host_id="single-worker",
        capabilities=("block",),
        max_workers=1,
        max_pending=4,
    )
    started = threading.Event()
    release = threading.Event()

    def blocked(_payload):
        started.set()
        release.wait(timeout=2)
        return "ok"

    core.register_handler(node.node_id, "block", blocked)
    _, future = core.submit("block", {}, node_id=node.node_id)
    assert started.wait(timeout=2)
    with pytest.raises(CapacityError, match="worker limit"):
        core.submit("block", {}, node_id=node.node_id)
    release.set()
    assert future.result(timeout=2) == "ok"
    core.shutdown()


def test_scheduler_skips_least_loaded_node_when_its_worker_slots_are_full():
    core = AICoreOne(max_workers=4, max_pending=8)
    node_a = core.create_virtual_node(
        host_id="host-a", capabilities=("hold",), max_workers=3, max_pending=4
    )
    node_b = core.create_virtual_node(
        host_id="host-b", capabilities=("hold",), max_workers=1, max_pending=2
    )
    started = threading.Event()
    release = threading.Event()
    calls = []
    calls_lock = threading.Lock()

    def blocked(payload):
        with calls_lock:
            calls.append(payload["id"])
            if len(calls) >= 3:
                started.set()
        release.wait(timeout=3)
        return payload["id"]

    core.register_handler(node_a.node_id, "hold", blocked)
    core.register_handler(node_b.node_id, "hold", blocked)
    _, a1 = core.submit("hold", {"id": 1}, node_id=node_a.node_id)
    _, a2 = core.submit("hold", {"id": 2}, node_id=node_a.node_id)
    _, b1 = core.submit("hold", {"id": 3}, node_id=node_b.node_id)
    assert started.wait(timeout=2)

    receipt, a3 = core.submit("hold", {"id": 4})
    assert receipt.node_id == node_a.node_id

    release.set()
    assert [future.result(timeout=2) for future in (a1, a2, b1, a3)] == [1, 2, 3, 4]
    assert core.snapshot()["reserved_global_workers"] == 0
    core.shutdown()


def test_resource_manager_reservations_follow_task_lifecycle():
    from worldcore.kernel.resources import ResourceManager

    manager = ResourceManager(cpu_units=8, memory_mb=512)
    manager.set_module_limits(
        "ai.core_one", tenant_id="tenant-a", cpu_units=2, memory_mb=128
    )
    core = AICoreOne(
        max_workers=1,
        max_pending=2,
        resource_manager=manager,
        resource_tenant_id="tenant-a",
        resource_cpu_units_per_task=1,
        resource_memory_mb_per_task=64,
    )
    node = core.create_virtual_node(
        host_id="accounted-local", capabilities=("hold",), max_workers=1
    )
    started = threading.Event()
    release = threading.Event()

    def blocked(_payload):
        started.set()
        release.wait(timeout=2)
        return "done"

    core.register_handler(node.node_id, "hold", blocked)
    receipt, future = core.submit("hold", {}, node_id=node.node_id)
    assert started.wait(timeout=2)
    assert manager.usage("ai.core_one", tenant_id="tenant-a").cpu_units == 1
    assert manager.usage("ai.core_one", tenant_id="tenant-a").memory_mb == 64
    assert core.snapshot()["active_resource_reservations"] == 1
    release.set()
    assert future.result(timeout=2) == "done"
    assert manager.usage("ai.core_one", tenant_id="tenant-a").cpu_units == 0
    assert manager.usage("ai.core_one", tenant_id="tenant-a").memory_mb == 0
    assert core.snapshot()["active_resource_reservations"] == 0
    assert receipt.task_id
    core.shutdown()


def test_resource_quota_denial_releases_scheduler_capacity():
    from worldcore.kernel.resources import ResourceManager

    manager = ResourceManager(cpu_units=8, memory_mb=512)
    manager.set_module_limits(
        "ai.core_one", tenant_id="tenant-a", cpu_units=1, memory_mb=32
    )
    core = AICoreOne(
        max_workers=1,
        max_pending=2,
        resource_manager=manager,
        resource_tenant_id="tenant-a",
        resource_memory_mb_per_task=64,
    )
    node = core.create_virtual_node(
        host_id="quota-local", capabilities=("work",), max_workers=1
    )
    core.register_handler(node.node_id, "work", lambda _payload: "should-not-run")
    with pytest.raises(ValueError, match="memory quota"):
        core.submit("work", {}, node_id=node.node_id)
    assert manager.snapshot()["active_reservations"] == 0
    assert core.snapshot()["reserved_global_workers"] == 0
    manager.set_module_limits("ai.core_one", tenant_id="tenant-a", cpu_units=1, memory_mb=64)
    _, future = core.submit("work", {}, node_id=node.node_id)
    assert future.result(timeout=2) == "should-not-run"
    core.shutdown()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"resource_cpu_units_per_task": 0},
        {"resource_cpu_units_per_task": True},
        {"resource_memory_mb_per_task": -1},
        {"resource_memory_mb_per_task": True},
    ],
)
def test_resource_accounting_rejects_invalid_per_task_estimates(kwargs):
    with pytest.raises(ValueError, match="positive integer"):
        AICoreOne(**kwargs)
