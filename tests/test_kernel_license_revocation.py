from base64 import b64encode
from datetime import datetime, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.kernel.licensing import canonical_license_payload
from worldcore.kernel.revocation import KernelLicenseRevocationVerifier


NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def revocation_fixture():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    verifier = KernelLicenseRevocationVerifier({"release-2026": public})

    def sign(sequence=1, revoked=None, **changes):
        payload = {
            "product_id": "globalbrokerai.kernel",
            "sequence": sequence,
            "issued_at": "2026-12-24T11:00:00Z",
            "revoked_license_ids": revoked or [],
        }
        payload.update(changes)
        return {
            "key_id": "release-2026",
            "payload": payload,
            "signature": b64encode(
                private.sign(canonical_license_payload(payload))
            ).decode("ascii"),
        }

    return verifier, sign


def test_verifies_signed_revocation_snapshot(revocation_fixture):
    verifier, sign = revocation_fixture
    result = verifier.verify(
        sign(revoked=["license-a", "license-b"]), now=NOW
    )
    assert result.valid is True
    assert result.sequence == 1
    assert result.revoked_license_ids == ("license-a", "license-b")


def test_rejects_replayed_or_older_snapshot(revocation_fixture):
    verifier, sign = revocation_fixture
    assert verifier.verify(sign(sequence=3), minimum_sequence=2, now=NOW).valid
    result = verifier.verify(sign(sequence=2), minimum_sequence=2, now=NOW)
    assert result.reason == "stale_sequence"


def test_rejects_tampered_snapshot(revocation_fixture):
    verifier, sign = revocation_fixture
    document = sign(revoked=["license-a"])
    document["payload"]["revoked_license_ids"] = []
    assert verifier.verify(document, now=NOW).reason == "invalid_signature"


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"sequence": True}, "invalid_sequence"),
        ({"product_id": "other.product"}, "wrong_product"),
        ({"revoked_license_ids": ["same", "same"]}, "invalid_revocation_list"),
        ({"issued_at": "2027-01-01T00:00:00Z"}, "issued_in_future"),
        ({"issued_at": "2026-12-24T11:00:00"}, "invalid_issued_at"),
    ],
)
def test_rejects_invalid_claims(revocation_fixture, changes, reason):
    verifier, sign = revocation_fixture
    result = verifier.verify(sign(**changes), now=NOW)
    assert result.reason == reason


def test_rejects_unknown_key_and_invalid_sequence_floor(revocation_fixture):
    verifier, sign = revocation_fixture
    document = sign()
    document["key_id"] = "unknown-key"
    assert verifier.verify(document, now=NOW).reason == "unknown_signing_key"
    assert verifier.verify(sign(), minimum_sequence=True, now=NOW).reason == (
        "invalid_minimum_sequence"
    )
