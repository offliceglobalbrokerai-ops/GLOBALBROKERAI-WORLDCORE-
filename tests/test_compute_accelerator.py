import pytest

from worldcore.ai.compute_accelerator import AdaptiveComputeAccelerator
from worldcore.ai.core_one import AICoreOne


def test_accelerator_batches_small_independent_items_and_preserves_order():
    core = AICoreOne(max_workers=2, max_pending=4)
    node = core.create_virtual_node(
        host_id="accelerator-local",
        capabilities=("double-batch",),
        max_workers=2,
        max_pending=4,
    )
    core.register_handler(
        node.node_id,
        "double-batch",
        lambda payload: [item * 2 for item in payload["items"]],
    )
    accelerator = AdaptiveComputeAccelerator()
    result = accelerator.execute_batch(
        core,
        "double-batch",
        range(10),
        workload_kind="mixed",
        node_id=node.node_id,
    )
    assert result.batch_count == 3
    assert result.batch_results == ([0, 2, 4, 6], [8, 10, 12, 14], [16, 18])
    assert len(result.task_receipts) == 3
    assert result.plan.max_in_flight <= 4
    assert accelerator.snapshot()["measured_items_per_second"]["mixed"] > 0
    core.shutdown()


def test_accelerator_uses_conservative_cpu_batching_and_large_payload_cap():
    core = AICoreOne(max_workers=4, max_pending=8)
    accelerator = AdaptiveComputeAccelerator()
    cpu_plan = accelerator.plan(core, workload_kind="cpu")
    network_plan = accelerator.plan(
        core, workload_kind="network", payload_bytes_per_item=128 * 1024
    )
    assert cpu_plan.batch_size == 1
    assert network_plan.batch_size <= 2
    core.shutdown()


def test_accelerator_rejects_unknown_workload_and_invalid_measurements():
    core = AICoreOne()
    accelerator = AdaptiveComputeAccelerator()
    with pytest.raises(ValueError, match="workload_kind"):
        accelerator.plan(core, workload_kind="quantum")
    with pytest.raises(ValueError, match="positive"):
        accelerator.record_batch("mixed", 0, 1.0)
    core.shutdown()


@pytest.mark.parametrize("elapsed", [0, -1, float("nan"), float("inf"), True])
def test_accelerator_rejects_invalid_elapsed_measurements(elapsed):
    accelerator = AdaptiveComputeAccelerator()
    with pytest.raises(ValueError, match="finite positive"):
        accelerator.record_batch("mixed", 4, elapsed)


@pytest.mark.parametrize("target", [0, -0.1, float("nan"), float("inf"), True])
def test_accelerator_rejects_invalid_target_durations(target):
    with pytest.raises(ValueError, match="finite positive"):
        AdaptiveComputeAccelerator(target_batch_seconds=target)
