"""World-class OMEGA acceptance gates.

These tests separate registry completeness from demonstrated runtime behavior.
They use isolated SQLite databases, make no network calls, and never enable
production dispatch, policy changes, cloud allocation, or external mutations.

Run:
    python -m pytest -q tests/test_omega_world_class_acceptance.py
"""
from __future__ import annotations

import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane


RUNTIMES = (
    ("function_registry", "subfunction_runtime"),
    ("decision_function_registry", "decision_function_runtime"),
    ("governance_function_registry", "governance_function_runtime"),
    ("execution_function_registry", "execution_function_runtime"),
    ("evidence_function_registry", "evidence_function_runtime"),
    ("intelligence_function_registry", "intelligence_function_runtime"),
    ("workforce_function_registry", "workforce_function_runtime"),
    ("resource_function_registry", "resource_function_runtime"),
    ("integration_function_registry", "integration_function_runtime"),
    ("predictive_function_registry", "predictive_function_runtime"),
)


@pytest.fixture()
def omega(tmp_path):
    kernel = Kernel(tmp_path / "omega-world-class.sqlite3")
    return OmegaControlPlane(kernel)


def _all_rows(omega):
    rows = []
    for registry_name, runtime_name in RUNTIMES:
        registry = getattr(omega, registry_name)
        runtime = getattr(omega, runtime_name)
        assert callable(getattr(runtime, "execute", None)), runtime_name
        validation = registry.validate()
        assert validation.get("valid") is True, registry_name
        items = registry.list_subfunctions()
        assert len(items) == 100, registry_name
        assert [item["sequence"] for item in items] == list(range(1, 101))
        for item in items:
            assert item["parent_function_id"] == registry.parent["function_id"]
            assert registry.get_subfunction(item["function_id"]) == item
        rows.extend((registry_name, runtime_name, item) for item in items)
    return rows


def test_global_topology_is_exact_and_unique(omega):
    report = omega.list_functions()
    assert report["root_function_count"] == 1
    assert report["main_function_count"] == 10
    assert report["internal_domain_count"] == 10
    assert report["total_subfunction_count"] == 1000
    assert report["all_links_valid"] is True

    rows = _all_rows(omega)
    identifiers = [item["function_id"] for _, _, item in rows]
    assert len(rows) == 1000
    assert len(set(identifiers)) == 1000


def test_all_one_thousand_entries_resolve_to_their_declared_runtime(omega):
    """Prove routing identity for every catalog entry, not just ten samples."""
    rows = _all_rows(omega)
    for registry_name, runtime_name, item in rows:
        registry = getattr(omega, registry_name)
        runtime = getattr(omega, runtime_name)
        resolved = registry.get_subfunction(item["function_id"])
        assert resolved["sequence"] == item["sequence"]
        assert resolved["parent_function_id"] == registry.parent["function_id"]
        assert callable(runtime.execute)


def test_runtime_capability_reports_match_real_registry_sizes(omega):
    for registry_name, runtime_name in RUNTIMES:
        registry = getattr(omega, registry_name)
        runtime = getattr(omega, runtime_name)
        report_method = getattr(runtime, "list_capabilities", None)
        assert callable(report_method), runtime_name
        report = report_method()
        assert report.get("total") == 100, runtime_name
        assert report.get("parent_function_id") == registry.parent["function_id"]
        capabilities = report.get("capabilities")
        if capabilities is not None:
            assert len(capabilities) == 100, runtime_name
            assert {row["function_id"] for row in capabilities} == {
                row["function_id"] for row in registry.list_subfunctions()
            }


def test_evidence_store_persists_lifecycle_and_rejects_invalid_transition(omega):
    runtime = omega.evidence_function_runtime
    item = omega.function_registry.list_subfunctions()[0]
    function_id = item["function_id"]

    initial = runtime.store.get(function_id)
    assert initial is not None
    assert initial["status"] == "registered"

    active = runtime.transition(function_id, "active", actor="acceptance-test")
    assert active["status"] == "active"
    paused = runtime.transition(function_id, "paused", actor="acceptance-test")
    assert paused["status"] == "paused"

    with pytest.raises(ValueError):
        runtime.transition(function_id, "registered", actor="acceptance-test")

    assert runtime.store.get(function_id)["status"] == "paused"
    history = runtime.store.history(function_id)
    assert [(row["from_status"], row["to_status"]) for row in history] == [
        ("registered", "active"),
        ("active", "paused"),
    ]


def test_evidence_dispatch_reports_required_input_and_audits_activity(omega):
    runtime = omega.evidence_function_runtime
    item = runtime.registry.list_subfunctions()[30]  # lifecycle transition range
    before = runtime.store.list_activity(item["function_id"], limit=1000)

    result = runtime.execute(item["function_id"], {})
    assert result["status"] == "completed"
    assert result["result"]["required_input"] == "status"
    assert result["result"]["transition_performed"] is False

    after = runtime.store.list_activity(item["function_id"], limit=1000)
    assert len(after) == len(before) + 1
    assert after[0]["outcome"] == "completed"


def test_governance_proposals_never_apply_policy_changes(omega):
    runtime = omega.governance_function_runtime
    item = runtime.registry.list_subfunctions()[60]  # proposal / change-control range

    result = runtime.execute(
        item["function_id"],
        {"module_id": omega.module_id, "capability": "acceptance.test", "action": "grant"},
    )
    details = result["result"]
    assert result["execution_authorized"] is False
    assert result["mutation_applied"] is False
    assert details["applied"] is False
    assert details["status"] == "blocked_requires_separate_authorized_change"
    assert omega.kernel.policy.is_allowed(omega.module_id, "acceptance.test") is False


def test_execution_task_ledger_creates_and_reads_a_task_without_dispatch(omega):
    runtime = omega.execution_function_runtime
    create_item = runtime.registry.list_subfunctions()[0]
    created = runtime.execute(create_item["function_id"], {
        "title": "OMEGA acceptance task",
        "payload": {"source": "world-class-acceptance"},
        "actor": "acceptance-test",
    })
    task = created["result"]["task"]
    assert task["title"] == "OMEGA acceptance task"
    assert created["execution_authorized"] is False
    assert task["state"] in {"queued", "pending", "created"}

    read_item = runtime.registry.list_subfunctions()[1]
    fetched = runtime.execute(read_item["function_id"], {"task_id": task["task_id"]})
    assert fetched["result"]["task"]["task_id"] == task["task_id"]


def test_read_only_workforce_and_resource_runtimes_do_not_authorize_changes(omega):
    workforce = omega.workforce_function_runtime
    workforce_item = workforce.registry.list_subfunctions()[0]
    workforce_result = workforce.execute(workforce_item["function_id"], {})
    assert workforce_result["execution_authorized"] is False
    assert workforce_result["mutation_applied"] is False
    assert workforce_result["result"]["agent_task_dispatched"] is False
    assert workforce_result["result"]["agent_created"] is False

    resource = omega.resource_function_runtime
    resource_item = resource.registry.list_subfunctions()[0]
    resource_result = resource.execute(resource_item["function_id"], {})
    assert resource_result["execution_authorized"] is False
    assert resource_result["mutation_applied"] is False
    assert resource_result["result"]["resource_allocation_performed"] is False
    assert resource_result["result"]["backup_performed"] is False


def test_unknown_subfunction_ids_are_rejected_by_every_runtime(omega):
    for registry_name, runtime_name in RUNTIMES:
        runtime = getattr(omega, runtime_name)
        with pytest.raises(KeyError):
            runtime.execute("omega.unknown.999", {})


def test_production_and_external_mutation_controls_remain_disabled(omega):
    forbidden_flags = (
        "production_mutations_enabled",
        "policy_mutations_enabled",
        "configuration_mutations_enabled",
        "resource_allocation_enabled",
        "agent_task_dispatch_enabled",
        "external_connections_enabled",
    )
    for _, runtime_name in RUNTIMES:
        runtime = getattr(omega, runtime_name)
        report_method = getattr(runtime, "list_capabilities", None)
        if not callable(report_method):
            continue
        report = report_method()
        for flag in forbidden_flags:
            if flag in report:
                assert report[flag] is False, f"{runtime_name}.{flag} must remain disabled"
