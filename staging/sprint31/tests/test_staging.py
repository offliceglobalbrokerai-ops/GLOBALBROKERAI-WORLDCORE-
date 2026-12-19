import pytest

from staging.sprint31.api_registry import ApiOperation, ApiRegistry
from staging.sprint31.release_readiness import (
    EvidenceStatus, ReleaseCheck, ReleaseReadiness,
)


def test_api_registry_registers_contract():
    registry = ApiRegistry()
    operation = ApiOperation(
        "tenant.read", "GET", "/api/v1/tenants/current", "v1", "identity"
    )
    registry.register(operation)
    assert registry.get("tenant.read") == operation


def test_api_registry_rejects_route_collision():
    registry = ApiRegistry()
    registry.register(ApiOperation("one", "GET", "/api/v1/x", "v1", "a"))
    with pytest.raises(ValueError, match="route collision"):
        registry.register(ApiOperation("two", "GET", "/api/v1/x", "v1", "b"))


def test_release_gate_blocks_missing_evidence():
    result = ReleaseReadiness().assess(())
    assert not result.ready
    assert "unit_tests" in result.missing


def test_release_gate_requires_evidence_reference():
    with pytest.raises(ValueError, match="requires evidence"):
        ReleaseReadiness().assess((
            ReleaseCheck("unit_tests", EvidenceStatus.PASS),
        ))


def test_release_gate_accepts_complete_evidence():
    checks = tuple(
        ReleaseCheck(name, EvidenceStatus.PASS, f"evidence/{name}.json")
        for name in ReleaseReadiness.REQUIRED
    )
    assert ReleaseReadiness().assess(checks).ready
