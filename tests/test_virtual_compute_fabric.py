"""Tests for the bounded 32x32 virtual compute fabric."""

from threading import Event

import pytest

from worldcore.compute.virtual_fabric import (
    FabricClosed,
    FabricFull,
    LOGICAL_LANES,
    VirtualComputeFabric,
    plan_worker_capacity,
)


def test_fabric_exposes_1024_logical_lanes_without_1024_workers():
    fabric = VirtualComputeFabric(max_workers=2, max_queued=3)
    snapshot = fabric.snapshot()
    assert LOGICAL_LANES == 1024
    assert snapshot["logical_groups"] == 32
    assert snapshot["lanes_per_group"] == 32
    assert snapshot["logical_lanes"] == 1024
    assert snapshot["max_workers"] == 2
    assert snapshot["max_in_flight"] == 5
    fabric.shutdown()


def test_lane_mapping_wraps_after_1024_and_rejects_invalid_sequence():
    assert VirtualComputeFabric.lane_for(0) == "g00-s00"
    assert VirtualComputeFabric.lane_for(31) == "g00-s31"
    assert VirtualComputeFabric.lane_for(32) == "g01-s00"
    assert VirtualComputeFabric.lane_for(1023) == "g31-s31"
    assert VirtualComputeFabric.lane_for(1024) == "g00-s00"
    with pytest.raises(ValueError):
        VirtualComputeFabric.lane_for(-1)


def test_fabric_bounds_work_and_recovers_capacity():
    started = Event()
    release = Event()

    def blocked():
        started.set()
        assert release.wait(timeout=2)
        return "ok"

    fabric = VirtualComputeFabric(max_workers=1, max_queued=1)
    first = fabric.submit(blocked)
    assert started.wait(timeout=2)
    second = fabric.submit(lambda: "queued")
    with pytest.raises(FabricFull):
        fabric.submit(lambda: "overload")
    release.set()
    assert first.result(timeout=2) == "ok"
    assert second.result(timeout=2) == "queued"
    replacement = fabric.submit(lambda: "recovered")
    assert replacement.result(timeout=2) == "recovered"
    fabric.shutdown()


def test_fabric_rejects_work_after_shutdown():
    fabric = VirtualComputeFabric(max_workers=1)
    fabric.shutdown()
    with pytest.raises(FabricClosed):
        fabric.submit(lambda: None)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"max_workers": 0},
        {"max_workers": True},
        {"max_workers": 1, "max_queued": 0},
        {"max_workers": 1, "max_queued": False},
    ],
)
def test_fabric_rejects_invalid_limits(kwargs):
    with pytest.raises(ValueError):
        VirtualComputeFabric(**kwargs)


def test_capacity_planner_respects_cpu_memory_and_hard_limits():
    assert plan_worker_capacity(
        available_memory_bytes=795 * 1024 * 1024,
        cpu_count=8,
        reserve_memory_bytes=512 * 1024 * 1024,
        memory_per_worker_bytes=192 * 1024 * 1024,
    ) == 1
    assert plan_worker_capacity(
        available_memory_bytes=8 * 1024**3,
        cpu_count=64,
        reserve_memory_bytes=512 * 1024**2,
        memory_per_worker_bytes=128 * 1024**2,
        hard_limit=32,
    ) == 32


@pytest.mark.parametrize(
    "kwargs",
    [
        {"available_memory_bytes": -1},
        {"available_memory_bytes": 1024, "memory_per_worker_bytes": 0},
        {"available_memory_bytes": 1024, "cpu_count": 0},
        {"available_memory_bytes": 1024, "hard_limit": 0},
        {"available_memory_bytes": True},
    ],
)
def test_capacity_planner_rejects_invalid_inputs(kwargs):
    with pytest.raises(ValueError):
        plan_worker_capacity(**kwargs)
