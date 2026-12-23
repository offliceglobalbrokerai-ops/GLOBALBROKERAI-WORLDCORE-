import pytest

from worldcore.ai.workforce import WORKERS, plan_work


def test_catalogue_has_unique_worker_ids_and_explicit_low_autonomy():
    ids = [worker.worker_id for worker in WORKERS]
    assert len(ids) == len(set(ids))
    assert all(worker.autonomy_level == "L0" for worker in WORKERS)


def test_selected_specialist_must_support_requested_task_type():
    worker_ids, steps = plan_work(
        "Review Python implementation", "development", ["software-developer"]
    )
    assert worker_ids == ["software-developer"]
    assert all(step["worker_id"] == "software-developer" for step in steps)

    with pytest.raises(ValueError, match="does not support task type"):
        plan_work("Review Python implementation", "development", ["marketing-specialist"])


def test_default_planner_selects_compatible_specialist():
    worker_ids, steps = plan_work("Summarize source material", "research")
    assert worker_ids == ["research-analyst"]
    assert {step["worker_id"] for step in steps} == {"research-analyst"}


def test_side_effect_actions_are_not_part_of_worker_capabilities():
    forbidden = {
        "send_message", "publish", "purchase", "payment", "transfer",
        "delete", "external_change", "account_change", "legal_submission", "deployment",
    }
    assert forbidden.isdisjoint({cap for worker in WORKERS for cap in worker.capabilities})
