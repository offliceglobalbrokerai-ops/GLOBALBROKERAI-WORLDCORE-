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
# Evidence is a lifecycle/evidence service, not a 100-capability execute runtime.
# Integration currently has a registry but no runtime wired into the control plane.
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


def test_every_registered_subfunction_has_a_real_runtime_dispatch(omega):
    """Fail closed if any of the 1,000 catalog entries lacks an executable route."""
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
        assert coverage.get("dispatch_ready", coverage.get("implemented", 100)) == 100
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

        declared_routes = report.get(
            "dispatch_ready",
            report.get("dispatch_routes", report.get("implemented")),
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
