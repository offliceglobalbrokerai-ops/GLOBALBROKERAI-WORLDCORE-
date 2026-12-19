import pytest

from worldcore.kernel.autonomous_research_loop import (
    AutonomousResearchLoop, ResearchLoopError, STAGES, STAGE_CONTROLS,
)


def valid_checks(stage):
    return {name: True for name in STAGE_CONTROLS[stage]}


def record(loop, stage):
    return loop.record_stage(
        stage, checks=valid_checks(stage), evidence_refs=(f"evidence:{stage}",),
        decision=f"{stage} accepted", details={"revision": 1},
    )


def test_ten_stages_and_one_hundred_controls_complete_in_order():
    loop = AutonomousResearchLoop(workflow_id="research-001")
    assert len(STAGES) == 10
    assert sum(len(items) for items in STAGE_CONTROLS.values()) == 100
    for stage in STAGES:
        record(loop, stage)
    snapshot = loop.snapshot()
    assert snapshot["complete"] is True
    assert snapshot["stage_count"] == 10
    assert snapshot["control_count"] == 100
    assert snapshot["next_stage"] is None


def test_out_of_order_or_failed_control_fails_closed():
    loop = AutonomousResearchLoop(workflow_id="research-002")
    with pytest.raises(ResearchLoopError, match="order"):
        record(loop, "hypothesis")
    checks = valid_checks("question")
    checks[next(iter(checks))] = False
    with pytest.raises(ResearchLoopError, match="explicitly true"):
        loop.record_stage("question", checks=checks, evidence_refs=("ref",), decision="go")


def test_missing_extra_or_unbounded_evidence_rejected():
    loop = AutonomousResearchLoop(workflow_id="research-003", max_evidence_refs=1)
    checks = valid_checks("question")
    checks.pop(next(iter(checks)))
    with pytest.raises(ResearchLoopError, match="control set"):
        loop.record_stage("question", checks=checks, evidence_refs=("ref",), decision="go")
    with pytest.raises(ResearchLoopError, match="exceed"):
        loop.record_stage("question", checks=valid_checks("question"),
                          evidence_refs=("a", "b"), decision="go")


def test_hash_chain_links_records_and_completion_is_immutable():
    loop = AutonomousResearchLoop(workflow_id="research-004")
    first = record(loop, "question")
    second = record(loop, "hypothesis")
    assert second["previous_sha256"] == first["event_sha256"]
    for stage in STAGES[2:]:
        record(loop, stage)
    with pytest.raises(ResearchLoopError, match="already complete"):
        record(loop, "publication")
