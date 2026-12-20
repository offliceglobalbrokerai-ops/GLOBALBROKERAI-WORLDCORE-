import pytest
from worldcore.asia_bridge import Case, Review, Status, BridgeError, CircuitBreaker, request_fingerprint


def reviewed(**overrides):
    fields = dict(identity_verified=True, partner_verified=True, lawful_basis_reviewed=True,
                  data_rights_verified=True, transfer_mechanism_approved=True,
                  sanctions_review_passed=True, export_controls_passed=True, human_approved=True)
    fields.update(overrides)
    return Review(**fields)


def test_trade_requires_human_and_compliance_approval():
    case = Case('one', 'tenant-a', 'CZ', 'CN', 'find manufacturer', 'trade')
    assert case.submit('submit') == Status.REVIEW
    assert case.decide(reviewed(human_approved=False), 'decision') == Status.BLOCKED
    with pytest.raises(BridgeError):
        case.complete('complete')


def test_training_data_personal_transfer_needs_all_gates():
    case = Case('two', 'tenant-a', 'CZ', 'CN', 'licensed AI dataset', 'training_data', True)
    case.submit('submit')
    assert case.decide(reviewed(transfer_mechanism_approved=False), 'decision') == Status.BLOCKED


def test_idempotency_and_approved_path():
    case = Case('three', 'tenant-b', 'CZ', 'JP', 'source supplier', 'trade')
    case.submit('s')
    assert case.submit('s') == Status.REVIEW
    assert case.decide(reviewed(), 'd') == Status.APPROVED
    assert case.complete('c') == Status.COMPLETED
    assert case.complete('c') == Status.COMPLETED
    assert len(case.events) == 4


def test_tenant_fingerprints_differ():
    assert request_fingerprint('a', 'x') != request_fingerprint('b', 'x')


def test_circuit_opens_and_requires_manual_reset():
    cb = CircuitBreaker(2)
    def fail():
        raise RuntimeError('provider down')
    with pytest.raises(RuntimeError): cb.call(fail)
    with pytest.raises(RuntimeError): cb.call(fail)
    with pytest.raises(BridgeError): cb.call(lambda: 'ok')
    cb.reset_by_operator()
    assert cb.call(lambda: 'ok') == 'ok'
