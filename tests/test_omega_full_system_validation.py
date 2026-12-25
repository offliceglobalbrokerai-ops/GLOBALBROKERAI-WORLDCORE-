"""Full OMEGA 1000 acceptance gate.

This suite deliberately distinguishes catalog coverage from executable behavior.
It never treats registry presence or a generic dispatch acknowledgement as proof
that a capability's business semantics are correct. Every executable route gets
an isolated smoke invocation; missing runtimes and rejected default contracts
are reported as failures that must be resolved before claiming full validation.

Run:
    python -m pytest -q tests/test_omega_full_system_validation.py

No GitHub Actions, cloud services, network access, or production mutations.
"""
from __future__ import annotations

from collections import Counter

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
    assert report["root_function_count"] == 1
    assert report["main_function_count"] == 10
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


def test_all_available_dispatches_are_read_only_smoke_executable(omega):
    """Exercise all 100 routes per runtime that actually exposes execute()."""
    items = _all_registry_items(omega)
    failures = []
    executed = 0
    for registry_name, runtime_name, row in items:
        runtime = getattr(omega, runtime_name, None)
        execute = getattr(runtime, "execute", None) if runtime is not None else None
        if not callable(execute):
            continue  # Reported as a hard failure by the runtime-coverage test above.
        try:
            result = execute(row["function_id"], {})
            assert isinstance(result, dict)
            assert result.get("status") == "completed"
            assert result.get("executed") is True
            assert result.get("function_id") == row["function_id"]
            assert result.get("mutation_applied", False) is False
            executed += 1
        except Exception as exc:  # noqa: BLE001 - preserve exact failing route in report
            failures.append(f"{row['function_id']}: {type(exc).__name__}: {exc}")
    assert not failures, (
        f"{len(failures)} subfunction smoke dispatches failed after {executed} "
        "successful dispatches: " + " | ".join(failures[:25])
    )
    assert executed == 1000, f"Expected 1000 executed routes, got {executed}"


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
