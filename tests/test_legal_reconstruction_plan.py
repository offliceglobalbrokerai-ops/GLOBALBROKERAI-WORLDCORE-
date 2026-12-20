import pytest

from worldcore.legal_reconstruction_plan import build_reconstruction_plan


def fragment(iri):
    return {"source_iri": iri, "record_family": "version_fragment"}


def relation(effective="2025-01-01", code="ZAMENUJE"):
    return {
        "source_iri": "urn:relation:1",
        "record_family": "consolidation_relation",
        "effective_from": effective,
        "instruction_code": code,
        "references": {
            "amendment_fragment": [{"iri": "urn:amendment"}],
            "source_fragment": [{"iri": "urn:source"}],
            "target_fragment": [{"iri": "urn:target"}],
        },
    }


def records():
    return [
        relation(),
        fragment("urn:amendment"),
        fragment("urn:source"),
        fragment("urn:target"),
    ]


def test_plan_lists_verified_steps_without_executing_them():
    plan = build_reconstruction_plan(records(), on_date="2025-01-01")
    assert plan["step_count"] == 1
    assert plan["blocker_count"] == 0
    assert plan["ready_for_human_review"] is True
    assert plan["text_assembled"] is False
    assert plan["automatic_execution"] is False
    assert plan["steps"][0]["operation_class"] == "replace"


def test_future_amendment_is_not_included_yet():
    plan = build_reconstruction_plan(records(), on_date="2024-12-31")
    assert plan["steps"] == []
    assert plan["blockers"] == []


def test_unknown_instruction_blocks_plan():
    data = records()
    data[0]["instruction_code"] = "UNKNOWN"
    plan = build_reconstruction_plan(data, on_date="2025-01-01")
    assert plan["step_count"] == 0
    assert plan["blockers"][0]["code"] == "instruction_not_in_verified_catalog"


def test_missing_endpoint_blocks_plan():
    data = records()
    data[0]["references"]["source_fragment"] = []
    plan = build_reconstruction_plan(data, on_date="2025-01-01")
    assert plan["blockers"][0]["code"].startswith("endpoint_missing_or_ambiguous")


def test_unresolved_endpoint_blocks_plan():
    data = records()
    data[0]["references"]["target_fragment"] = [{"iri": "urn:not-imported"}]
    plan = build_reconstruction_plan(data, on_date="2025-01-01")
    assert plan["blockers"][0]["code"].startswith("endpoint_not_resolved")


def test_invalid_effective_date_is_blocked():
    data = records()
    data[0]["effective_from"] = "2025-02-30"
    plan = build_reconstruction_plan(data, on_date="2025-03-01")
    assert plan["blockers"][0]["code"] == "invalid_or_missing_effective_date"


def test_invalid_query_date_is_rejected():
    with pytest.raises(ValueError, match="real ISO calendar date"):
        build_reconstruction_plan(records(), on_date="2025-02-30")


def test_multiple_steps_are_ordered_by_effective_date():
    data = records()
    second = relation("2024-06-01", "VKLADA")
    second["source_iri"] = "urn:relation:0"
    data.append(second)
    plan = build_reconstruction_plan(data, on_date="2025-01-01")
    assert [step["effective_from"] for step in plan["steps"]] == [
        "2024-06-01", "2025-01-01"
    ]
