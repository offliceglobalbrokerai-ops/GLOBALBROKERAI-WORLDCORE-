"""Structural OMEGA 1000 validation gate.

This suite verifies the ten registries, their 1,000 stable identifiers, runtime
availability, and each runtime's declared route coverage. It deliberately does
not invoke every handler with an empty payload: real operations have different
input contracts, and a fabricated request would test validation errors rather
than business behavior. Handler semantics require separate contract-specific
tests; registry presence and declared dispatch coverage are not proof of
production readiness.

Run:
    python -m pytest -q tests/test_omega_full_system_validation.py

No GitHub Actions, cloud services, network access, or production mutations.
"""
from __future__ import annotations

import pytest

from worldcore.kernel import Kernel
from worldcore.omega import OmegaControlPlane


# The names mirror OmegaControlPlane's registry/runtime attributes.
# All ten domains expose a runtime; capability reports distinguish implemented
# handlers, adapter-backed routes, and stateful operations requiring input.
RUNTIME_BINDINGS = (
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
    kernel = Kernel(tmp_path / "omega-full-validation.sqlite3")
    return OmegaControlPlane(kernel)


def _declared_route_count(report):
    """Return an explicitly reported route count; never infer or default to 100."""
    for key in ("dispatch_ready", "dispatchable", "dispatch_routes", "implemented"):
        value = report.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _all_registry_items(omega):
    items = []
    for registry_name, runtime_name in RUNTIME_BINDINGS:
        registry = getattr(omega, registry_name, None)
        assert registry is not None, f"Missing registry: {registry_name}"
        validation = registry.validate()
        assert validation.get("valid") is True, f"Invalid registry: {registry_name}"
        rows = registry.list_subfunctions()
        assert len(rows) == 100, f"{registry_name}: expected 100, got {len(rows)}"
        assert [row["sequence"] for row in rows] == list(range(1, 101)), (
            f"{registry_name}: sequence must be exactly 1..100"
        )
        for row in rows:
            assert row["parent_function_id"] == registry.parent["function_id"]
            assert row["function_id"].endswith(f".{row['sequence']:03d}")
        items.extend((registry_name, runtime_name, row) for row in rows)
    return items


def test_omega_has_exactly_ten_functions_and_one_thousand_linked_subfunctions(omega):
    report = omega.list_functions()
    assert report["main_function_count"] == 1
    assert report["internal_domain_count"] == 10
    assert report["total_subfunction_count"] == 1000
    assert report["all_links_valid"] is True
    items = _all_registry_items(omega)
    ids = [row["function_id"] for _, _, row in items]
    assert len(ids) == 1000
    assert len(set(ids)) == 1000


def test_every_registered_subfunction_is_assigned_to_a_runtime_entrypoint(omega):
    """Verify every catalog entry is assigned to a runtime exposing execute()."""
    items = _all_registry_items(omega)
    missing = []
    for registry_name, runtime_name, row in items:
        runtime = getattr(omega, runtime_name, None)
        if runtime is None or not callable(getattr(runtime, "execute", None)):
            missing.append(
                f"{row['function_id']} ({registry_name} -> {runtime_name})"
            )
    assert not missing, (
        f"{len(missing)} subfunctions have no executable runtime; "
        "first missing routes: " + ", ".join(missing[:20])
    )


@pytest.mark.parametrize(
    "registry_name,runtime_name",
    RUNTIME_BINDINGS,
    ids=[entry[0] for entry in RUNTIME_BINDINGS],
)
def test_each_runtime_reports_complete_capability_coverage(omega, registry_name, runtime_name):
    registry = getattr(omega, registry_name)
    runtime = getattr(omega, runtime_name, None)
    assert runtime is not None, f"{runtime_name} is not wired into OmegaControlPlane"
    coverage_method = getattr(runtime, "validate_coverage", None)
    if callable(coverage_method):
        coverage = coverage_method()
        assert coverage.get("valid") is True
        route_count = _declared_route_count(coverage)
        assert route_count is not None, (
            f"{runtime_name} coverage report has no explicit route count"
        )
        assert route_count == 100, (
            f"{runtime_name} validates {route_count} of 100 routes"
        )
    capabilities_method = getattr(runtime, "list_capabilities", None)
    assert callable(capabilities_method), f"{runtime_name} has no capability report"
    report = capabilities_method()
    assert report.get("total") == 100
    assert report.get("parent_function_id") == registry.parent["function_id"]


def test_every_runtime_declares_all_100_routes_without_production_mutation(omega):
    """Check declared route coverage without invoking handlers with fabricated inputs.

    Empty payloads are not valid for every business operation. Calling every
    handler with {} would test missing-input behavior, not route availability,
    and could create misleading failures or evidence records.
    """
    for registry_name, runtime_name in RUNTIME_BINDINGS:
        registry = getattr(omega, registry_name)
        runtime = getattr(omega, runtime_name)
        report = runtime.list_capabilities()
        assert report.get("parent_function_id") == registry.parent["function_id"]
        assert report.get("total") == 100

        declared_routes = _declared_route_count(report)
        assert declared_routes is not None, (
            f"{runtime_name} capability report has no explicit route count"
        )
        assert declared_routes == 100, (
            f"{runtime_name} declares {declared_routes!r} of 100 routes ready"
        )

        capabilities = report.get("capabilities")
        if capabilities is not None:
            assert len(capabilities) == 100, (
                f"{runtime_name} must describe all 100 registered capabilities"
            )
            capability_ids = {item.get("function_id") for item in capabilities}
            registry_ids = {
                item["function_id"] for item in registry.list_subfunctions()
            }
            assert capability_ids == registry_ids, (
                f"{runtime_name} capability report does not match its registry"
            )



def test_execution_center_distinguishes_implemented_routes_from_placeholders(omega):
    """A declared route is not automatically a completed implementation."""
    report = omega.execution_function_runtime.list_capabilities()
    implemented = report.get("implemented_stateful_routes")
    placeholders = report.get("record_only_placeholder_routes")
    assert isinstance(implemented, int) and not isinstance(implemented, bool)
    assert isinstance(placeholders, int) and not isinstance(placeholders, bool)
    assert implemented >= 0
    assert placeholders >= 0
    assert implemented + placeholders == 100
    assert report.get("dispatch_enabled") is False
    assert report.get("execution_authorized") is False


def test_central_brain_has_no_unbound_adapter_services(omega):
    """Every declared adapter must resolve to a real allowlisted service method."""
    report = omega.subfunction_runtime.list_capabilities()
    adapters = report.get("adapters")
    assert isinstance(adapters, dict)
    assert adapters.get("total") == 61
    assert adapters.get("connected") == 61
    assert adapters.get("awaiting_service_binding") == 0
    coverage = report.get("coverage")
    assert isinstance(coverage, dict)
    assert coverage.get("valid") is True
    assert coverage.get("dispatchable") == 100


def test_no_runtime_claims_production_mutation_authority(omega):
    """The validation harness itself must not authorize live production changes."""
    for _, runtime_name in RUNTIME_BINDINGS:
        runtime = getattr(omega, runtime_name, None)
        if runtime is None:
            continue
        report_method = getattr(runtime, "list_capabilities", None)
        if not callable(report_method):
            continue
        report = report_method()
        for key in (
            "production_mutations_enabled",
            "policy_mutations_enabled",
            "configuration_mutations_enabled",
            "resource_allocation_enabled",
            "agent_task_dispatch_enabled",
        ):
            if key in report:
                assert report[key] is False, f"{runtime_name} unexpectedly enables {key}"


def test_central_brain_read_only_handlers_follow_their_payload_contracts(omega):
    """Exercise representative native handlers with valid, operation-specific inputs.

    These calls are inventory, status, audit-read, validation, and planning
    operations. They do not dispatch agents, change policy, or contact providers.
    """
    runtime = omega.subfunction_runtime
    prefix = "pico.omega.central_brain"

    cases = (
        (
            1, {"command": "  inspect   OMEGA  "},
            lambda value: value["result"]["command"] == "inspect OMEGA",
        ),
        (
            2, {"text": " normalize   this "},
            lambda value: value["result"]["command"] == "normalize this",
        ),
        (
            6, {"command": "deploy to production"},
            lambda value: value["result"]["execution_authorized"] is False,
        ),
        (11, {}, lambda value: isinstance(value["result"]["modules"], list)),
        (13, {}, lambda value: value["result"]["total_subfunction_count"] == 1000),
        (14, {}, lambda value: value["result"]["count"] == 100),
        (17, {}, lambda value: value["result"]["valid"] is True),
        (18, {}, lambda value: value["result"]["valid"] is True),
        (19, {}, lambda value: isinstance(value["result"]["nodes"], list)),
        (21, {}, lambda value: isinstance(value["result"], dict)),
        (24, {"limit": 10}, lambda value: isinstance(value["result"]["workflows"], list)),
        (26, {"limit": 10}, lambda value: isinstance(value["result"]["reviews"], list)),
        (37, {"limit": 10}, lambda value: isinstance(value["result"]["decisions"], list)),
        (41, {}, lambda value: isinstance(value["result"], dict)),
        (43, {"limit": 10}, lambda value: isinstance(value["result"], dict)),
        (51, {}, lambda value: value["result"]["execution_authorized"] is False),
        (
            52, {"module_id": omega.module_id, "capability": "module.read"},
            lambda value: isinstance(value["result"]["allowed"], bool),
        ),
        (61, {}, lambda value: isinstance(value["result"], dict)),
        (63, {}, lambda value: isinstance(value["result"]["services"], dict)),
        (66, {}, lambda value: isinstance(value["result"], dict)),
        (80, {"limit": 10}, lambda value: isinstance(value["result"], dict)),
        (91, {}, lambda value: isinstance(value["result"], dict)),
        (93, {}, lambda value: isinstance(value["result"], dict)),
        (95, {"limit": 10}, lambda value: isinstance(value["result"], dict)),
        (96, {}, lambda value: value["result"]["valid"] is True),
        (97, {}, lambda value: value["result"]["omega_version"] == omega.version),
        (100, {}, lambda value: value["result"]["valid"] is True),
    )

    for sequence, payload, assertion in cases:
        function_id = f"{prefix}.{sequence:03d}"
        result = runtime.execute(function_id, payload)
        assert result["status"] == "completed", function_id
        assert result["executed"] is True, function_id
        assert assertion(result), function_id


def test_central_brain_rejects_invalid_native_handler_inputs(omega):
    """Invalid input must fail closed instead of returning a successful result."""
    runtime = omega.subfunction_runtime
    prefix = "pico.omega.central_brain"

    with pytest.raises(ValueError, match="payload.command"):
        runtime.execute(f"{prefix}.001", {"command": "   "})
    with pytest.raises(TypeError, match="payload must be an object"):
        runtime.execute(f"{prefix}.001", ["not", "an", "object"])
    with pytest.raises(KeyError, match="Unknown OMEGA subfunction"):
        runtime.execute(f"{prefix}.999", {})


def test_decision_center_analysis_handlers_follow_payload_contracts(omega):
    """Exercise deterministic analysis paths without authorizing a decision."""
    runtime = omega.decision_function_runtime
    prefix = omega.decision_function_registry.parent["function_id"]
    cases = (
        (2, {"subject": "  choose   a provider "},
         lambda result: result["subject"] == "choose a provider" and result["normalized"]),
        (3, {"subject": "Select a provider", "options": [
            {"option_id": "a"}, {"option_id": "b"}]},
         lambda result: result["complete"] is True),
        (7, {"subject": "Grant access"},
         lambda result: result["execution_authorized"] is False
         and result["human_review_required"] is False),
        (11, {"options": [
            {"option_id": "a", "title": "Option A"},
            {"option_id": "b", "title": "Option B"}]},
         lambda result: result["unique_ids"] is True),
        (16, {"evidence": [{"reference": "local-test"}]},
         lambda result: result["evidence_count"] == 1),
        (26, {"criteria": [{"name": "cost", "weight": 0.6},
                           {"name": "quality", "weight": 0.4}]},
         lambda result: result["weights_valid"] is True
         and result["weight_total"] == 1.0),
        (30, {"options": [{"option_id": "a", "cost": 10, "risk": 1}]},
         lambda result: result["cost_values"] == [10]),
        (41, {"budget": 100, "options": [{"option_id": "a", "cost": 50}]},
         lambda result: result["within_budget"] == [True]),
        (63, {"reservations": [], "approval_conditions": ["human_review"]},
         lambda result: result["human_approval_required"] is True
         and result["execution_authorized"] is False),
        (85, {}, lambda result: isinstance(result["decisions"], list)),
        (99, {}, lambda result: result["execution_authorized"] is False
         and result["registry"]["valid"] is True),
    )

    for sequence, payload, assertion in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert assertion(result["result"]), sequence


def test_decision_center_approval_workflow_fails_closed_without_identity_provider(omega):
    """Approval cases may be prepared locally, but state changes need verified identity."""
    runtime = omega.decision_function_runtime
    prefix = omega.decision_function_registry.parent["function_id"]

    created = runtime.execute(
        f"{prefix}.066",
        {"subject": "Test-only approval", "purpose": "isolated contract test"},
    )
    assert created["status"] == "completed"
    assert created["result"]["status"] == "created"
    case_id = created["result"]["case"]["case_id"]

    history = runtime.execute(f"{prefix}.078", {"case_id": case_id})
    assert history["status"] == "completed"
    assert history["result"]["case"]["state"] == "pending"
    assert history["result"]["history"]

    blocked = runtime.execute(
        f"{prefix}.070",
        {"case_id": case_id, "approval_scope": "omega:approval:approve"},
    )
    assert blocked["status"] == "identity_provider_required"
    assert blocked["executed"] is False
    assert blocked["execution_authorized"] is False
    assert runtime.approvals.get(case_id)["state"] == "pending"


def test_decision_center_rejects_malformed_analysis_and_approval_inputs(omega):
    runtime = omega.decision_function_runtime
    prefix = omega.decision_function_registry.parent["function_id"]

    with pytest.raises(ValueError, match="subject must be text"):
        runtime.execute(f"{prefix}.002", {"subject": 123})
    with pytest.raises(ValueError, match="each option must be an object"):
        runtime.execute(f"{prefix}.011", {"options": ["invalid"]})
    with pytest.raises(ValueError, match="criteria must be a list"):
        runtime.execute(f"{prefix}.026", {"criteria": "invalid"})
    with pytest.raises(ValueError, match="approval subject"):
        runtime.execute(f"{prefix}.066", {"subject": " "})


def test_governance_center_read_only_inspection_contracts(omega):
    """Exercise governance inventory, identity, authority, and audit inspections."""
    runtime = omega.governance_function_runtime
    prefix = omega.governance_function_registry.parent["function_id"]
    cases = (
        (1, {"subject": "Review access policy", "scope": "module.read"},
         lambda result: result["request_valid"] is True
         and result["recorded"] is False),
        (11, {}, lambda result: isinstance(result["modules"], list)),
        (21, {}, lambda result: isinstance(result["capability_grants"], dict)),
        (31, {"module_id": omega.module_id, "capability": "module.read"},
         lambda result: isinstance(result["allowed"], bool)),
        (41, {}, lambda result: result["external_identity_proof_required"] is True
         and result["identity_verified"] is False),
        (51, {}, lambda result: result["human_oversight_required"] is True
         and result["emergency_stop_executed"] is False),
        (71, {}, lambda result: result["compliance_certified"] is False
         and result["human_review_required"] is True),
        (81, {"risk": {"level": "high"}},
         lambda result: result["risk_assessment_automated"] is False),
        (91, {}, lambda result: result["export_created"] is False),
        (99, {}, lambda result: result["policy_mutations_enabled"] is False),
        (100, {}, lambda result: result["mutation_applied"] is False),
    )

    for sequence, payload, assertion in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert result["mutation_applied"] is False, sequence
        assert assertion(result["result"]), sequence


def test_governance_center_policy_change_requests_never_mutate_policy(omega):
    """Grant/revoke requests are proposals only and leave kernel policy unchanged."""
    runtime = omega.governance_function_runtime
    prefix = omega.governance_function_registry.parent["function_id"]
    module_id = omega.module_id
    capability = "omega.test.permission"
    before = omega.kernel.policy.is_allowed(module_id, capability)

    for action in ("grant", "revoke"):
        result = runtime.execute(
            f"{prefix}.061",
            {"module_id": module_id, "capability": capability, "action": action},
        )
        assert result["status"] == "completed"
        assert result["result"]["applied"] is False
        assert result["result"]["status"] == "blocked_requires_separate_authorized_change"
        assert omega.kernel.policy.is_allowed(module_id, capability) is before


def test_governance_center_rejects_invalid_policy_change_requests(omega):
    runtime = omega.governance_function_runtime
    prefix = omega.governance_function_registry.parent["function_id"]

    with pytest.raises(ValueError, match="action must be"):
        runtime.execute(
            f"{prefix}.061",
            {"module_id": omega.module_id, "capability": "module.read", "action": "delete"},
        )
    with pytest.raises(ValueError, match="module_id is required"):
        runtime.execute(f"{prefix}.061", {"capability": "module.read"})
    with pytest.raises(ValueError, match="subject must be text"):
        runtime.execute(f"{prefix}.001", {"subject": 123})


def test_execution_center_task_ledger_lifecycle_contracts(omega):
    """Verify task CRUD and allowed state transitions in the isolated test database."""
    runtime = omega.execution_function_runtime
    prefix = omega.execution_function_registry.parent["function_id"]

    created = runtime.execute(
        f"{prefix}.001",
        {"title": "Isolated OMEGA contract test", "payload": {"source": "pytest"}},
    )
    task = created["result"]["task"]
    task_id = task["task_id"]
    assert created["status"] == "completed"
    assert created["execution_authorized"] is False
    assert task["state"] == "queued"
    assert task["payload"] == {"source": "pytest"}

    fetched = runtime.execute(f"{prefix}.002", {"task_id": task_id})
    assert fetched["result"]["task"]["task_id"] == task_id
    listed = runtime.execute(f"{prefix}.003", {"state": "queued", "limit": 10})
    assert any(item["task_id"] == task_id for item in listed["result"]["tasks"])

    runtime.tasks.transition(task_id, "planned", actor="test")
    runtime.tasks.transition(task_id, "running", actor="test")
    paused = runtime.execute(f"{prefix}.037", {"task_id": task_id, "actor": "test"})
    assert paused["result"]["task"]["state"] == "paused"
    resumed = runtime.execute(f"{prefix}.038", {"task_id": task_id, "actor": "test"})
    assert resumed["result"]["task"]["state"] == "running"
    completed = runtime.execute(f"{prefix}.089", {"task_id": task_id, "actor": "test"})
    assert completed["result"]["task"]["state"] == "completed"
    assert [row["to_state"] for row in runtime.tasks.history(task_id)] == [
        "queued", "planned", "running", "paused", "running", "completed",
    ]


def test_execution_center_rejects_invalid_task_transitions_and_inputs(omega):
    runtime = omega.execution_function_runtime
    prefix = omega.execution_function_registry.parent["function_id"]

    with pytest.raises(ValueError, match="title must be non-empty"):
        runtime.execute(f"{prefix}.001", {"title": " "})

    created = runtime.execute(f"{prefix}.001", {"title": "Cancellation test"})
    task_id = created["result"]["task"]["task_id"]

    with pytest.raises(ValueError, match="Invalid execution task transition"):
        runtime.execute(f"{prefix}.038", {"task_id": task_id})
    cancelled = runtime.execute(f"{prefix}.039", {"task_id": task_id})
    assert cancelled["result"]["task"]["state"] == "cancelled"

    with pytest.raises(ValueError, match="unknown task state"):
        runtime.tasks.list(state="not-a-state")
    with pytest.raises(KeyError, match="Execution task not found"):
        runtime.execute(f"{prefix}.037", {"task_id": "missing-task"})


def test_execution_center_placeholders_never_dispatch_work(omega):
    """A placeholder route records only acceptance and cannot start external work."""
    runtime = omega.execution_function_runtime
    prefix = omega.execution_function_registry.parent["function_id"]
    before = runtime.list_capabilities()

    result = runtime.execute(f"{prefix}.004", {"note": "contract test"})
    assert result["status"] == "completed"
    assert result["result"]["accepted"] is True
    assert result["result"]["mutation_applied"] is False
    assert result["result"]["dispatch_enabled"] is False
    assert result["execution_authorized"] is False

    after = runtime.list_capabilities()
    assert after["implemented_stateful_routes"] == before["implemented_stateful_routes"]
    assert after["record_only_placeholder_routes"] == before["record_only_placeholder_routes"]


def test_evidence_center_registration_lifecycle_history_and_activity_contracts(omega):
    """Exercise persistent evidence operations using the fixture's isolated SQLite DB."""
    runtime = omega.evidence_function_runtime
    prefix = omega.evidence_function_registry.parent["function_id"]
    target = "pico.omega.central_brain.001"

    synchronized = runtime.execute(f"{prefix}.001", {})
    assert synchronized["result"]["coverage_valid"] is True
    assert synchronized["result"]["registered_count"] == 1000

    listed = runtime.execute(
        f"{prefix}.011",
        {"parent_function_id": "pico.omega.central_brain", "limit": 5},
    )
    assert len(listed["result"]["evidence"]) == 5

    fetched = runtime.execute(f"{prefix}.021", {"function_id": target})
    assert fetched["result"]["evidence"]["function_id"] == target
    assert fetched["result"]["evidence"]["status"] == "registered"

    inspected = runtime.execute(f"{prefix}.031", {"function_id": target})
    assert inspected["result"]["transition_performed"] is False
    assert inspected["result"]["required_input"] == "status"
    assert inspected["result"]["current_evidence"]["status"] == "registered"
    assert runtime.get_evidence(target)["status"] == "registered"

    activated = runtime.execute(
        f"{prefix}.031",
        {"function_id": target, "status": "active", "actor": "pytest"},
    )
    assert activated["result"]["transition_performed"] is True
    assert activated["result"]["evidence"]["status"] == "active"

    history = runtime.execute(f"{prefix}.041", {"function_id": target})
    assert [row["to_status"] for row in history["result"]["history"]] == ["active"]

    recorded = runtime.execute(
        f"{prefix}.051",
        {"function_id": target, "operation": "contract_check",
         "actor": "pytest", "details": {"safe": True}},
    )
    assert recorded["result"]["activity"]["operation"] == "contract_check"

    activities = runtime.execute(
        f"{prefix}.061", {"function_id": target, "limit": 10}
    )
    assert any(
        row["operation"] == "contract_check"
        for row in activities["result"]["activity"]
    )

    summary = runtime.execute(f"{prefix}.071", {})
    assert summary["result"]["evidence_count"] == 1000
    assert summary["result"]["synchronization"]["coverage_valid"] is True


def test_evidence_center_rejects_invalid_lifecycle_and_activity_inputs(omega):
    runtime = omega.evidence_function_runtime
    prefix = omega.evidence_function_registry.parent["function_id"]
    target = "pico.omega.central_brain.001"

    with pytest.raises(ValueError, match="status must be non-empty text"):
        runtime.execute(
            f"{prefix}.031", {"function_id": target, "status": ""}
        )
    with pytest.raises(ValueError, match="unknown subfunction status"):
        runtime.execute(
            f"{prefix}.031", {"function_id": target, "status": "unknown"}
        )
    with pytest.raises(KeyError, match="Subfunction evidence not found"):
        runtime.execute(
            f"{prefix}.051",
            {"function_id": "missing.subfunction", "operation": "test"},
        )


def test_intelligence_center_dispatches_bounded_local_analysis_contracts(omega):
    """Exercise one valid route from each intelligence handler family."""
    runtime = omega.intelligence_function_runtime
    prefix = omega.intelligence_function_registry.parent["function_id"]
    cases = (
        (1, {}, lambda result: isinstance(result["modules"], list)),
        (11, {"query": "local"}, lambda result: result["external_sources_checked"] is False),
        (21, {"limit": 10}, lambda result: result["training_executed"] is False),
        (31, {"query": "compare local options"},
         lambda result: result["external_research_performed"] is False),
        (41, {}, lambda result: result["new_agent_created"] is False
         and result["agent_configuration_changed"] is False),
        (51, {"limit": 10},
         lambda result: result["automatic_repair_performed"] is False),
        (61, {"scenario": {"module_failure": "simulated"}},
         lambda result: result["environment_modified"] is False),
        (71, {"metrics": {"baseline": 10}},
         lambda result: result["changes_applied"] is False),
        (81, {"title": "Test proposal", "objective": "Review architecture"},
         lambda result: result["files_created"] is False
         and result["approval_required"] is True),
        (90, {"title": "Test interface", "objective": "Review API"},
         lambda result: result["module_registered"] is False),
    )

    for sequence, payload, assertion in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert result["mutation_applied"] is False, sequence
        assert assertion(result["result"]), sequence


def test_intelligence_center_rejects_malformed_local_analysis_inputs(omega):
    runtime = omega.intelligence_function_runtime
    prefix = omega.intelligence_function_registry.parent["function_id"]

    with pytest.raises(ValueError, match="limit must be an integer"):
        runtime.execute(f"{prefix}.011", {"limit": 0})
    with pytest.raises(ValueError, match="options must be a list"):
        runtime.execute(f"{prefix}.031", {"options": "not-a-list"})
    with pytest.raises(ValueError, match="scenario must be an object"):
        runtime.execute(f"{prefix}.061", {"scenario": []})
    with pytest.raises(ValueError, match="module_id contains unsupported"):
        runtime.execute(f"{prefix}.081", {"module_id": "../unsafe"})


def test_workforce_center_read_only_inventory_contracts(omega):
    """Verify workforce views never create agents, change configuration, or dispatch tasks."""
    runtime = omega.workforce_function_runtime
    prefix = omega.workforce_function_registry.parent["function_id"]
    cases = (
        (1, {"limit": 10},
         lambda result: isinstance(result["capability_catalog"]["capabilities"], list)),
        (21, {"limit": 5},
         lambda result: isinstance(result["task_inventory"], list)
         and len(result["task_inventory"]) <= 5),
        (41, {"limit": 5},
         lambda result: result["team_management"]["team_creation_performed"] is False),
        (61, {"limit": 10},
         lambda result: result["authorization_review"]["authorization_granted"] is False),
        (100, {},
         lambda result: isinstance(result["capability_catalog"]["capabilities"], list)),
    )

    for sequence, payload, assertion in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert result["mutation_applied"] is False, sequence
        assert result["result"]["agent_task_dispatched"] is False, sequence
        assert result["result"]["agent_created"] is False, sequence
        assert result["result"]["configuration_changed"] is False, sequence
        assert assertion(result["result"]), sequence


def test_workforce_center_rejects_invalid_inventory_limits(omega):
    runtime = omega.workforce_function_runtime
    prefix = omega.workforce_function_registry.parent["function_id"]

    for limit in (0, 501, True, "10"):
        with pytest.raises(ValueError, match="limit must be an integer"):
            runtime.execute(f"{prefix}.021", {"limit": limit})


def test_resource_center_local_inventory_and_review_contracts(omega):
    """Exercise all ten resource handler families without allocating or mutating resources."""
    runtime = omega.resource_function_runtime
    prefix = omega.resource_function_registry.parent["function_id"]
    cases = (
        (1, {}, "inventory"),
        (11, {}, "monitoring"),
        (21, {}, "capacity"),
        (31, {}, "environments"),
        (41, {}, "availability"),
        (51, {"requested_resources": {"workers": 2}}, "allocation_plan"),
        (61, {"limits": {"workers": 4}}, "limits"),
        (71, {"backup_metadata": {"label": "test-only"}}, "backup_review"),
        (81, {}, "risk_review"),
        (91, {}, "report"),
    )

    for sequence, payload, expected_category in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        details = result["result"]
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert result["mutation_applied"] is False, sequence
        assert details["category"] == expected_category, sequence
        assert details["resource_allocation_performed"] is False, sequence
        assert details["infrastructure_changed"] is False, sequence
        assert details["backup_performed"] is False, sequence
        assert details["external_connection_opened"] is False, sequence
        assert details["human_approval_required"] is True, sequence
        assert "resource_snapshot" in details, sequence


def test_resource_center_rejects_invalid_limits_and_payloads(omega):
    runtime = omega.resource_function_runtime
    prefix = omega.resource_function_registry.parent["function_id"]

    for limit in (0, 501, True, "100"):
        with pytest.raises(ValueError, match="limit must be an integer"):
            runtime.execute(f"{prefix}.001", {"limit": limit})
    with pytest.raises(ValueError, match="payload must be an object"):
        runtime.execute(f"{prefix}.001", [])


def test_integration_center_contract_validation_families(omega):
    """Exercise all ten integration contract families without connecting providers."""
    runtime = omega.integration_function_runtime
    prefix = omega.integration_function_registry.parent["function_id"]
    cases = (
        (1, {"contract": {"contract_id": "local-test", "provider": "internal"}},
         "contract_identity"),
        (11, {"contract": {"endpoint": "/health", "method": "GET",
                           "authentication": {"required": True}}},
         "api_contract"),
        (21, {"contract": {"fields": [{"name": "id"}, {"name": "label"}],
                           "locale": "cs-CZ"}},
         "data_contract"),
        (31, {"contract": {"event_name": "module.updated", "producer": "kernel",
                           "consumers": ["omega"], "idempotency_key": "event-id"}},
         "event_contract"),
        (41, {"contract": {"adapter_type": "local",
                           "input_mapping": {}, "output_mapping": {}}},
         "adapter_contract"),
        (51, {"contract": {"version": "1"}, "schema": {"type": "object"}},
         "contract_validation"),
        (61, {"contract": {"dependencies": ["kernel"], "timeout": 5}},
         "dependency_policy"),
        (71, {"contract": {"connector_type": "test",
                           "capabilities": ["read"]}},
         "connector_inventory"),
        (81, {"contract": {"tenant_scope": "local",
                           "transport_encryption": "required"}},
         "security_review"),
        (91, {"contract": {"test_scenarios": [{"name": "smoke"}],
                           "test_result": {"status": "passed"}}},
         "quality_and_lifecycle"),
    )

    for sequence, payload, expected_group in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        details = result["result"]
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert result["mutation_applied"] is False, sequence
        assert details["group"] == expected_group, sequence
        assert details["connector_invoked"] is False, sequence
        assert details["external_data_transmitted"] is False, sequence
        assert details["secret_values_persisted"] is False, sequence
        assert details["production_configuration_changed"] is False, sequence
        assert details["human_approval_required_for_external_operations"] is True, sequence


def test_integration_center_reports_missing_contract_fields_without_connecting(omega):
    runtime = omega.integration_function_runtime
    prefix = omega.integration_function_registry.parent["function_id"]

    result = runtime.execute(
        f"{prefix}.001",
        {"contract": {"contract_id": "local-test"},
         "required_fields": ["contract_id", "provider", "consumer"]},
    )
    details = result["result"]
    assert details["contract_valid"] is False
    assert details["missing_required_fields"] == ["provider", "consumer"]
    assert details["connector_invoked"] is False


def test_integration_center_rejects_malformed_contracts(omega):
    runtime = omega.integration_function_runtime
    prefix = omega.integration_function_registry.parent["function_id"]

    with pytest.raises(ValueError, match="contract must be an object"):
        runtime.execute(f"{prefix}.001", {"contract": []})
    with pytest.raises(ValueError, match="contract.fields must be a list"):
        runtime.execute(f"{prefix}.021", {"contract": {"fields": "invalid"}})
    with pytest.raises(ValueError, match="contract.dependencies must be a list"):
        runtime.execute(f"{prefix}.061", {"contract": {"dependencies": "invalid"}})


def test_predictive_center_local_analysis_and_proposal_contracts(omega):
    """Exercise all ten predictive handler families using only local snapshots."""
    runtime = omega.predictive_function_runtime
    prefix = omega.predictive_function_registry.parent["function_id"]
    cases = (
        (
            1, {},
            lambda result: result["system"]["measurement_scope"]
            == "local_omega_kernel_and_audit",
        ),
        (11, {"metrics": {"cpu": [1, 2, 3]}},
         lambda result: result["telemetry_source"] == "operator_supplied_metrics"),
        (21, {"metrics": {"requests": [10, 12, 14]}},
         lambda result: result["prediction_method"] == "bounded_linear_endpoint_slope"),
        (31, {"metrics": {"latency": [10, 20, 30]}},
         lambda result: result["automatic_repair_performed"] is False),
        (41, {"scenario": {"module_id": omega.module_id}},
         lambda result: result["production_environment_modified"] is False),
        (51, {"metrics": {"memory": [20, 25, 30]}},
         lambda result: result["changes_applied"] is False),
        (61, {"change": {"module_id": omega.module_id}},
         lambda result: result["change_applied"] is False),
        (71, {"context": {"source": "pytest"}},
         lambda result: result["proposal_only"] is True
         and result["changes_applied"] is False),
        (81, {}, lambda result: result["automatic_authority_granted"] is False
         and result["production_mutation_performed"] is False),
        (91, {"metrics": {"queue_depth": [1, 2, 3]}},
         lambda result: result["model_training_performed"] is False
         and result["model_weights_changed"] is False),
    )

    for sequence, payload, assertion in cases:
        result = runtime.execute(f"{prefix}.{sequence:03d}", payload)
        assert result["status"] == "completed", sequence
        assert result["executed"] is True, sequence
        assert result["execution_authorized"] is False, sequence
        assert result["mutation_applied"] is False, sequence
        assert result["human_approval_required"] is True, sequence
        assert assertion(result["result"]), sequence


def test_predictive_center_validates_metrics_limits_and_chain_inputs(omega):
    runtime = omega.predictive_function_runtime
    prefix = omega.predictive_function_registry.parent["function_id"]

    with pytest.raises(ValueError, match="limit must be an integer"):
        runtime.execute(f"{prefix}.001", {"limit": 0})
    with pytest.raises(ValueError, match="metric cpu must be a list"):
        runtime.execute(f"{prefix}.011", {"metrics": {"cpu": "invalid"}})
    with pytest.raises(ValueError, match="out-of-range value"):
        runtime.execute(f"{prefix}.011", {"metrics": {"cpu": [float("nan")]}})
    with pytest.raises(ValueError, match="payloads must be an object"):
        runtime.execute_chain([])
    with pytest.raises(ValueError, match="sequence in 1..100"):
        runtime.execute_chain({101: {}})
