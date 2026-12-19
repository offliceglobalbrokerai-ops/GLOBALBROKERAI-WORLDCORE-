"""Tests for policy-driven pre-execution trust decisions."""
import pytest

from worldcore.kernel.execution_trust_gate import (
    ExecutionContext,
    ExecutionPolicyError,
    ExecutionTrustGate,
)


HASH = "a" * 64


def context(**changes):
    values = {
        "plugin_id": "sample.plugin",
        "tenant_id": "tenant-42",
        "artifact_sha256": HASH,
        "trust_level": "trusted",
        "data_classification": "public",
        "requested_capabilities": (),
        "network_access": False,
    }
    values.update(changes)
    return ExecutionContext(**values)


def test_public_trusted_workload_gets_process_profile():
    decision = ExecutionTrustGate().require_approved(context())
    assert decision["required_isolation_profile"] == "process"
    assert decision["network_mode"] == "deny"
    assert decision["approved"] is True


def test_untrusted_code_requires_microvm():
    decision = ExecutionTrustGate().require_approved(
        context(trust_level="untrusted")
    )
    assert decision["required_isolation_profile"] == "microvm"


def test_confidential_data_requires_microvm_even_for_trusted_plugin():
    decision = ExecutionTrustGate().require_approved(
        context(data_classification="confidential")
    )
    assert decision["required_isolation_profile"] == "microvm"


def test_verified_internal_workload_requires_gvisor():
    decision = ExecutionTrustGate().require_approved(
        context(trust_level="verified", data_classification="internal")
    )
    assert decision["required_isolation_profile"] == "gvisor"


def test_missing_required_profile_blocks():
    gate = ExecutionTrustGate(supported_profiles=("process", "gvisor"))
    with pytest.raises(ExecutionPolicyError, match="required_isolation_profile_unavailable"):
        gate.require_approved(context(trust_level="untrusted"))


def test_unapproved_capability_blocks():
    gate = ExecutionTrustGate(allowed_capabilities=("storage.read",))
    with pytest.raises(ExecutionPolicyError, match="capability_not_allowed"):
        gate.require_approved(
            context(requested_capabilities=("storage.read", "secrets.read"))
        )


def test_network_is_denied_by_default_and_can_be_explicitly_allowed():
    with pytest.raises(ExecutionPolicyError, match="network_access_not_allowed"):
        ExecutionTrustGate().require_approved(context(network_access=True))
    decision = ExecutionTrustGate(allow_network=True).require_approved(
        context(network_access=True)
    )
    assert decision["network_mode"] == "allow"


def test_decision_is_deterministic_for_identical_context():
    gate = ExecutionTrustGate(policy_version="2.1.0")
    first = gate.evaluate(context())
    second = gate.evaluate(context())
    assert first["decision_sha256"] == second["decision_sha256"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"tenant_id": ""},
        {"artifact_sha256": "NOT-A-DIGEST"},
        {"trust_level": "unknown"},
        {"data_classification": "secret"},
        {"requested_capabilities": ("same", "same")},
        {"network_access": 1},
    ],
)
def test_invalid_context_is_rejected(kwargs):
    with pytest.raises(ValueError):
        context(**kwargs)
