from copy import deepcopy
from datetime import datetime, timedelta, timezone
import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.kernel.licensing import (
    KernelLicenseVerifier,
    canonical_license_payload,
)


NOW = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def signed_license():
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    payload = {
        "license_id": "lic-2026-0001",
        "product_id": "globalbrokerai.kernel",
        "edition": "professional",
        "issued_at": "2026-12-24T10:00:00Z",
        "not_before": "2026-12-24T10:00:00Z",
        "expires_at": "2027-12-24T10:00:00Z",
        "customer_id": "customer-001",
        "tenant_id": "tenant-001",
        "features": ["kernel.audit.export", "kernel.repair.planner"],
    }

    def build(claims):
        signature = private_key.sign(canonical_license_payload(claims))
        return {
            "key_id": "release-2026",
            "payload": claims,
            "signature": base64.b64encode(signature).decode("ascii"),
        }

    return public_key, payload, build


def test_verifies_valid_offline_license_and_feature(signed_license):
    public_key, payload, build = signed_license
    verifier = KernelLicenseVerifier({"release-2026": public_key})

    result = verifier.verify(
        build(payload),
        tenant_id="tenant-001",
        feature="kernel.repair.planner",
        now=NOW,
    )

    assert result.valid is True
    assert result.reason == "valid"
    assert result.license_id == "lic-2026-0001"
    assert result.edition == "professional"
    assert result.allows("kernel.repair.planner") is True
    assert result.allows("kernel.unlisted") is False


def test_rejects_unknown_signing_key(signed_license):
    public_key, payload, build = signed_license
    document = build(payload)
    document["key_id"] = "retired-key"
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        document, now=NOW
    )
    assert result.reason == "unknown_signing_key"


def test_rejects_tampered_claims(signed_license):
    public_key, payload, build = signed_license
    document = build(payload)
    document["payload"]["edition"] = "enterprise"
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        document, now=NOW
    )
    assert result.reason == "invalid_signature"


def test_rejects_expired_license(signed_license):
    public_key, payload, build = signed_license
    claims = deepcopy(payload)
    claims["expires_at"] = "2026-12-24T11:59:59Z"
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(claims), now=NOW
    )
    assert result.reason == "expired"


def test_rejects_license_not_yet_valid(signed_license):
    public_key, payload, build = signed_license
    claims = deepcopy(payload)
    claims["not_before"] = "2026-12-24T12:00:01Z"
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(claims), now=NOW
    )
    assert result.reason == "not_yet_valid"


def test_rejects_wrong_product(signed_license):
    public_key, payload, build = signed_license
    claims = deepcopy(payload)
    claims["product_id"] = "another.product"
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(claims), now=NOW
    )
    assert result.reason == "wrong_product"


def test_enforces_tenant_scope(signed_license):
    public_key, payload, build = signed_license
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(payload), tenant_id="tenant-002", now=NOW
    )
    assert result.reason == "tenant_scope_mismatch"


def test_rejects_unlicensed_feature(signed_license):
    public_key, payload, build = signed_license
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(payload), tenant_id="tenant-001",
        feature="kernel.execution.remote", now=NOW,
    )
    assert result.reason == "feature_not_licensed"


@pytest.mark.parametrize(
    "change",
    [
        lambda claims: claims.update(extra_claim="unexpected"),
        lambda claims: claims.update(features=["bad feature"]),
        lambda claims: claims.update(features=["kernel.audit", "kernel.audit"]),
        lambda claims: claims.update(expires_at="2027-01-01T00:00:00"),
        lambda claims: claims.update(issued_at="2027-01-01T00:00:00Z"),
    ],
)
def test_rejects_invalid_claims(signed_license, change):
    public_key, payload, build = signed_license
    claims = deepcopy(payload)
    change(claims)
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(claims), now=NOW
    )
    assert result.valid is False
    assert result.reason in {
        "invalid_claim_schema",
        "invalid_validity_window",
        "issued_in_future",
    }


def test_rejects_naive_verification_time(signed_license):
    public_key, payload, build = signed_license
    result = KernelLicenseVerifier({"release-2026": public_key}).verify(
        build(payload), now=datetime(2026, 12, 24, 12, 0)
    )
    assert result.reason == "invalid_verification_time"


def test_canonical_serialization_is_order_independent():
    left = {"edition": "professional", "features": ["kernel.audit"]}
    right = {"features": ["kernel.audit"], "edition": "professional"}
    assert canonical_license_payload(left) == canonical_license_payload(right)


def test_rejects_empty_or_invalid_public_key_configuration():
    with pytest.raises(ValueError):
        KernelLicenseVerifier({})
    with pytest.raises(ValueError):
        KernelLicenseVerifier({"release-2026": b"short"})
