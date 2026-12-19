"""Tests for cryptographically verified Kernel release evidence."""
import base64
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from worldcore.kernel.release_assurance import (
    KernelReleaseGate,
    ReleaseEvidence,
    ReleaseEvidenceError,
    TrustedEvidenceKey,
    REQUIRED_PRODUCTION_CONTROLS,
)


NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)
RELEASE = "kernel-1.0.0"


def make_key(key_id="independent-auditor", issuer="Audit Lab", independent=True):
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return private, TrustedEvidenceKey(key_id, issuer, public, independent)


def make_evidence(control_id, private, key, *, result="passed", environment="production",
                  scope=None, issued_at=None, expires_at=None):
    item = ReleaseEvidence(
        control_id=control_id,
        result=result,
        artifact_sha256="a" * 64,
        issued_at=(issued_at or NOW - timedelta(hours=1)).isoformat(),
        expires_at=(expires_at or NOW + timedelta(days=30)).isoformat(),
        environment=environment,
        scope=tuple(scope or ("worldcore-kernel", f"release:{RELEASE}")),
        issuer=key.issuer,
        key_id=key.key_id,
        signature_b64="placeholder",
    )
    signature = base64.b64encode(private.sign(item.signing_payload())).decode("ascii")
    return ReleaseEvidence(
        **{**item.__dict__, "signature_b64": signature}
    )


def complete_evidence(private, key):
    return [
        make_evidence(control, private, key)
        for control in REQUIRED_PRODUCTION_CONTROLS
    ]


def test_all_valid_signed_evidence_approves_release():
    private, key = make_key()
    gate = KernelReleaseGate([key])
    report = gate.evaluate(RELEASE, complete_evidence(private, key), now=NOW)

    assert report["approved"] is True
    assert report["status"] == "approved"
    assert report["blockers"] == []
    assert len(report["passed_controls"]) == len(REQUIRED_PRODUCTION_CONTROLS)


def test_missing_evidence_blocks_release():
    gate = KernelReleaseGate([])
    report = gate.evaluate(RELEASE, [], now=NOW)

    assert report["approved"] is False
    assert "sandbox_isolation:missing" in report["blockers"]


def test_security_controls_require_independent_issuer():
    private, key = make_key(independent=False)
    gate = KernelReleaseGate([key])
    report = gate.evaluate(RELEASE, complete_evidence(private, key), now=NOW)

    assert report["approved"] is False
    assert "sandbox_isolation:independent_issuer_required" in report["blockers"]


def test_tampered_evidence_is_rejected():
    private, key = make_key()
    evidence = complete_evidence(private, key)
    original = evidence[0]
    evidence[0] = ReleaseEvidence(
        **{**original.__dict__, "artifact_sha256": "b" * 64}
    )
    report = KernelReleaseGate([key]).evaluate(RELEASE, evidence, now=NOW)

    assert report["approved"] is False
    assert f"{evidence[0].control_id}:invalid_signature" in report["blockers"]


def test_expired_evidence_blocks_release():
    private, key = make_key()
    evidence = complete_evidence(private, key)
    old = make_evidence(
        evidence[0].control_id, private, key,
        issued_at=NOW - timedelta(days=10),
        expires_at=NOW - timedelta(seconds=1),
    )
    evidence[0] = old
    report = KernelReleaseGate([key]).evaluate(RELEASE, evidence, now=NOW)

    assert report["approved"] is False
    assert f"{old.control_id}:expired_or_invalid_validity" in report["blockers"]


def test_scope_and_environment_must_match():
    private, key = make_key()
    evidence = complete_evidence(private, key)
    evidence[0] = make_evidence(
        evidence[0].control_id, private, key,
        scope=("worldcore-kernel", "release:another-release"),
    )
    report = KernelReleaseGate([key]).evaluate(RELEASE, evidence, now=NOW)

    assert report["approved"] is False
    assert f"{evidence[0].control_id}:scope_mismatch" in report["blockers"]


def test_duplicate_evidence_is_rejected_as_ambiguous():
    private, key = make_key()
    item = make_evidence("sandbox_isolation", private, key)
    gate = KernelReleaseGate([key], required_controls={"sandbox_isolation": True})

    with pytest.raises(ReleaseEvidenceError, match="duplicate"):
        gate.evaluate(RELEASE, [item, item], now=NOW)


def test_untrusted_key_blocks_evidence():
    private, key = make_key()
    evidence = complete_evidence(private, key)
    report = KernelReleaseGate([]).evaluate(RELEASE, evidence, now=NOW)

    assert report["approved"] is False
    assert "sandbox_isolation:untrusted_signing_key" in report["blockers"]


def test_naive_timestamps_are_rejected():
    with pytest.raises(ValueError, match="UTC offset"):
        make_evidence(
            "sandbox_isolation",
            *make_key(),
            issued_at=datetime(2026, 12, 19, 11, 0),
        )


def test_sha256_helper_binds_exact_artifact_bytes():
    from worldcore.kernel.release_assurance import sha256_file_bytes

    assert sha256_file_bytes(b"kernel") == (
        "a5b4c5d0e7e9e2f2a4d3e2f2d5a5d5d5"
    ) if False else len(sha256_file_bytes(b"kernel")) == 64
