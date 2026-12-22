import threading

import pytest

from worldcore.ai.core_one import AICoreOne, CapacityError
from worldcore.ai.resource_governor import (
    DeviceResourceGovernor,
    ResourceSample,
)


def test_governor_limits_workers_by_cpu_and_available_physical_memory():
    governor = DeviceResourceGovernor(
        base_max_workers=16,
        reserve_memory_bytes=1 << 30,
        bytes_per_worker=512 << 20,
    )
    budget = governor.evaluate(
        ResourceSample(
            cpu_count=8,
            memory_total_bytes=8 << 30,
            memory_available_bytes=3 << 30,
            cpu_load_percent=20,
        )
    )
    assert budget.cpu_worker_limit == 6
    assert budget.memory_worker_limit == 4
    assert budget.max_workers == 4
    assert budget.pressure == "normal"


def test_governor_reduces_admission_under_high_cpu_pressure():
    governor = DeviceResourceGovernor(
        base_max_workers=8,
        reserve_memory_bytes=0,
        bytes_per_worker=1,
    )
    budget = governor.evaluate(
        ResourceSample(4, 8 << 30, 8 << 30, cpu_load_percent=95)
    )
    assert budget.max_workers == 2
    assert budget.pressure == "high"


def test_governor_applies_live_limit_without_terminating_existing_work():
    core = AICoreOne(max_workers=2, max_pending=4)
    node = core.create_virtual_node(
        host_id="governor-host", capabilities=("hold",), max_workers=2, max_pending=4
    )
    started = threading.Event()
    release = threading.Event()

    def blocked(_payload):
        started.set()
        release.wait(timeout=2)
        return "ok"

    core.register_handler(node.node_id, "hold", blocked)
    governor = DeviceResourceGovernor(
        base_max_workers=2, reserve_memory_bytes=0, bytes_per_worker=1,
        cpu_utilization_target=1.0,
    )
    governor.apply(core, ResourceSample(1, 1024, 1024, cpu_load_percent=0))
    _, first = core.submit("hold", {}, node_id=node.node_id)
    assert started.wait(timeout=2)
    with pytest.raises(CapacityError, match="runtime resource budget"):
        core.submit("hold", {}, node_id=node.node_id)
    release.set()
    assert first.result(timeout=2) == "ok"
    governor.apply(core, ResourceSample(2, 1024, 1024, cpu_load_percent=0))
    _, second = core.submit("hold", {}, node_id=node.node_id)
    assert second.result(timeout=2) == "ok"
    core.shutdown()


@pytest.mark.parametrize(
    "sample",
    [
        ResourceSample(0, 100, 50),
        ResourceSample(2, 100, 101),
        ResourceSample(2, -1, 0),
        ResourceSample(2, 100, 50, cpu_load_percent=101),
    ],
)
def test_governor_rejects_invalid_resource_samples(sample):
    with pytest.raises(ValueError):
        DeviceResourceGovernor(base_max_workers=2).evaluate(sample)


def test_governor_snapshot_explains_that_swap_is_not_physical_memory():
    governor = DeviceResourceGovernor(base_max_workers=2)
    governor.evaluate(ResourceSample(2, 2048, 1024))
    assert governor.snapshot()["swap_counted_as_physical_memory"] is False
