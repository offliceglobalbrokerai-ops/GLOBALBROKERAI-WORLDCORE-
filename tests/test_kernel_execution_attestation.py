"""Tests for signed execution attestations and replay protection."""
import copy
import hashlib
import json
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from worldcore.kernel.execution_attestation import (
    ExecutionAttestationError, ExecutionAttestationSigner, ExecutionAttestationVerifier,
)

def with_digest(body, field):
    result = dict(body)
    result[field] = hashlib.sha256(json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")).hexdigest()
    return result

def passing_evidence():
    decision = with_digest({
        "approved": True, "status": "approved", "plugin_id": "sample.plugin",
        "tenant_id": "tenant-1", "artifact_sha256": "a" * 64,
    }, "decision_sha256")
    report = with_digest({
        "verified": True, "status": "verified", "pid": 4321,
        "process_start_time_ticks": "98765",
    }, "report_sha256")
    return decision, report

def verifier_for(private_key):
    consumed = set()
    def consume(key_id, nonce, expires_at):
        identity = (key_id, nonce)
        if identity in consumed:
            return False
        consumed.add(identity)
        return True
    return ExecutionAttestationVerifier(
        trusted_keys={"control-plane-1": private_key.public_key()}, consume_nonce=consume,
    )

def make_envelope(private_key, nonce="n" * 32, ttl=60):
    decision, report = passing_evidence()
    return ExecutionAttestationSigner(
        key_id="control-plane-1", private_key=private_key,
    ).issue(decision, report, issued_at=1000, ttl_seconds=ttl, nonce=nonce)

def test_signed_attestation_verifies_and_returns_bound_identity():
    private_key = Ed25519PrivateKey.generate()
    result = verifier_for(private_key).verify(make_envelope(private_key), now=1020)
    assert result["verified"] is True
    assert result["tenant_id"] == "tenant-1"
    assert result["pid"] == 4321

def test_replay_is_rejected():
    private_key = Ed25519PrivateKey.generate()
    verifier = verifier_for(private_key)
    envelope = make_envelope(private_key)
    verifier.verify(envelope, now=1020)
    with pytest.raises(ExecutionAttestationError, match="already consumed"):
        verifier.verify(envelope, now=1020)

def test_tampering_invalidates_embedded_digest_or_signature():
    private_key = Ed25519PrivateKey.generate()
    envelope = copy.deepcopy(make_envelope(private_key))
    envelope["decision"]["tenant_id"] = "other-tenant"
    with pytest.raises(ExecutionAttestationError, match="digest|signature"):
        verifier_for(private_key).verify(envelope, now=1020)

def test_expired_attestation_is_rejected():
    private_key = Ed25519PrivateKey.generate()
    envelope = make_envelope(private_key, ttl=10)
    with pytest.raises(ExecutionAttestationError, match="not currently valid"):
        verifier_for(private_key).verify(envelope, now=1011)

@pytest.mark.parametrize("decision,report", [
    ({"approved": False, "status": "blocked"}, passing_evidence()[1]),
    (passing_evidence()[0], {"verified": False, "status": "blocked"}),
])
def test_signer_refuses_non_passing_evidence(decision, report):
    signer = ExecutionAttestationSigner(
        key_id="control-plane-1", private_key=Ed25519PrivateKey.generate(),
    )
    with pytest.raises(ExecutionAttestationError):
        signer.issue(decision, report)

def test_signer_rejects_modified_embedded_digest():
    private_key = Ed25519PrivateKey.generate()
    decision, report = passing_evidence()
    decision["tenant_id"] = "tampered"
    signer = ExecutionAttestationSigner(key_id="control-plane-1", private_key=private_key)
    with pytest.raises(ExecutionAttestationError, match="digest"):
        signer.issue(decision, report)

def test_unknown_signing_key_is_rejected():
    private_key = Ed25519PrivateKey.generate()
    envelope = make_envelope(private_key)
    other_key = Ed25519PrivateKey.generate()
    verifier = ExecutionAttestationVerifier(
        trusted_keys={"different-key-id": other_key.public_key()},
        consume_nonce=lambda key_id, nonce, expires_at: True,
    )
    with pytest.raises(ExecutionAttestationError, match="not trusted"):
        verifier.verify(envelope, now=1020)
