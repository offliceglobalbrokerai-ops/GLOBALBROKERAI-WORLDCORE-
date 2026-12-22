from datetime import datetime, timedelta, timezone

import pytest

from worldcore.omega import (
    ApprovalAuthority, ApprovalDecision, Capability, Decision, Mechanism,
    MechanismRegistry, OmegaDirector, OperationRequest, Principal,
)
from worldcore.omega.authority import ApprovalQuorum


def _request(action="read", risk="normal"):
    return OperationRequest("req-1", Principal("agent-1", "agent"),
                            action, "doc:1", risk)


def test_omega_is_central_director_but_not_self_authorizing():
    omega = OmegaDirector()
    assert omega.status.role == "CENTRAL_SECURITY_DIRECTOR"
    assert omega.status.operational_lifetime_years >= 15
    proposal = omega.propose({"action": "deploy_security_generation"})
    assert proposal["state"] == "PROPOSED"
    assert proposal["approval_required"] is True
    assert not hasattr(omega, "execute")


def test_policy_denies_without_capability():
    result = OmegaDirector().assess(_request(), ())
    assert result.decision == Decision.DENY


def test_policy_allows_matching_unexpired_capability():
    cap = Capability("cap-1", "agent-1", frozenset({"read"}),
                     frozenset({"doc:1"}), datetime.now(timezone.utc) + timedelta(minutes=2),
                     "policy-authority")
    result = OmegaDirector().assess(_request(), (cap,))
    assert result.decision == Decision.ALLOW


def test_policy_requires_approval_for_protected_operation():
    cap = Capability("cap-2", "agent-1", frozenset({"change_policy"}),
                     frozenset({"policy"}), datetime.now(timezone.utc) + timedelta(minutes=2),
                     "policy-authority")
    request = OperationRequest("req-2", Principal("agent-1", "agent"),
                               "change_policy", "policy")
    result = OmegaDirector().assess(request, (cap,))
    assert result.decision == Decision.REQUIRE_APPROVAL


def test_capability_requires_timezone_aware_expiry():
    with pytest.raises(ValueError):
        Capability("cap", "agent", frozenset({"read"}), frozenset({"doc"}),
                   datetime.now(), "issuer")


def test_approval_requires_two_distinct_domains():
    quorum = ApprovalQuorum()
    a = ApprovalAuthority("a", "policy", "key-a")
    b = ApprovalAuthority("b", "verification", "key-b")
    assert quorum.evaluate(((a, True), (b, True))) == ApprovalDecision.APPROVED
    assert quorum.evaluate(((a, True),)) == ApprovalDecision.PENDING
    assert quorum.evaluate(((a, True), (b, False))) == ApprovalDecision.REJECTED


def test_mechanism_registry_rejects_missing_invariants_and_duplicate_ids():
    registry = MechanismRegistry()
    item = Mechanism("trust-root", "establish identity", (), ("identity",), (),
                     "identity boundary", ("no-self-grant",), "low", (), ("test-trust",))
    registry.register(item)
    with pytest.raises(ValueError):
        registry.register(item)


def test_mechanism_registry_checks_dependencies():
    registry = MechanismRegistry()
    item = Mechanism("policy", "enforce permissions", (), (), ("trust-root",),
                     "policy boundary", ("deny-by-default",), "medium", (), ("test-policy",))
    with pytest.raises(ValueError):
        registry.register(item)
