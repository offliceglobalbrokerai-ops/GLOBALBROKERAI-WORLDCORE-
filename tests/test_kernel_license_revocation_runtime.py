from base64 import b64encode
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.kernel import (
    Kernel, KernelLicenseRevocationVerifier, KernelLicenseVerifier,
)
from worldcore.kernel.licensing import canonical_license_payload


def _signed_documents():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    claims = {
        "license_id": "license-to-revoke",
        "product_id": "globalbrokerai.kernel",
        "edition": "professional",
        "issued_at": (now - timedelta(minutes=2)).isoformat(),
        "not_before": (now - timedelta(minutes=1)).isoformat(),
        "expires_at": (now + timedelta(days=30)).isoformat(),
        "customer_id": "customer-revocation-test",
        "tenant_id": "tenant-revocation-test",
        "features": ["kernel.repair.planner"],
    }
    license_document = {
        "key_id": "release-2026",
        "payload": claims,
        "signature": b64encode(
            private.sign(canonical_license_payload(claims))
        ).decode("ascii"),
    }
    revocation_claims = {
        "product_id": "globalbrokerai.kernel",
        "sequence": 1,
        "issued_at": now.isoformat(),
        "revoked_license_ids": ["license-to-revoke"],
    }
    revocation_document = {
        "key_id": "release-2026",
        "payload": revocation_claims,
        "signature": b64encode(
            private.sign(canonical_license_payload(revocation_claims))
        ).decode("ascii"),
    }
    cleared_claims = {
        "product_id": "globalbrokerai.kernel",
        "sequence": 2,
        "issued_at": now.isoformat(),
        "revoked_license_ids": [],
    }
    cleared_document = {
        "key_id": "release-2026",
        "payload": cleared_claims,
        "signature": b64encode(
            private.sign(canonical_license_payload(cleared_claims))
        ).decode("ascii"),
    }
    return (
        KernelLicenseVerifier({"release-2026": public}),
        KernelLicenseRevocationVerifier({"release-2026": public}),
        license_document,
        revocation_document,
        cleared_document,
    )


def test_revocation_blocks_entitlement_and_survives_restart(tmp_path):
    license_verifier, revocation_verifier, license_doc, revocation_doc, cleared_doc = (
        _signed_documents()
    )
    database = tmp_path / "revocation.sqlite3"
    kernel = Kernel(
        database,
        license_verifier=license_verifier,
        license_revocation_verifier=revocation_verifier,
    )
    kernel.install_license(license_doc, tenant_id="tenant-revocation-test")
    kernel.require_license_feature(
        "kernel.repair.planner", tenant_id="tenant-revocation-test"
    )

    installed = kernel.install_license_revocations(revocation_doc)
    assert installed.valid is True
    assert installed.sequence == 1
    with pytest.raises(PermissionError, match="license_revoked"):
        kernel.install_license(license_doc, tenant_id="tenant-revocation-test")
    with pytest.raises(PermissionError, match="license_revoked"):
        kernel.require_license_feature(
            "kernel.repair.planner", tenant_id="tenant-revocation-test"
        )
    kernel.close()

    restored = Kernel(
        database,
        license_verifier=license_verifier,
        license_revocation_verifier=revocation_verifier,
    )
    with pytest.raises(PermissionError, match="license_revoked"):
        restored.require_license_feature(
            "kernel.repair.planner", tenant_id="tenant-revocation-test"
        )


def test_rejects_stale_revocation_snapshot_without_replacing_current(tmp_path):
    license_verifier, revocation_verifier, license_doc, revocation_doc, cleared_doc = (
        _signed_documents()
    )
    kernel = Kernel(
        tmp_path / "stale.sqlite3",
        license_verifier=license_verifier,
        license_revocation_verifier=revocation_verifier,
    )
    kernel.install_license(license_doc, tenant_id="tenant-revocation-test")
    kernel.install_license_revocations(revocation_doc)
    with pytest.raises(PermissionError, match="stale_sequence"):
        kernel.install_license_revocations(revocation_doc)
    with pytest.raises(PermissionError, match="license_revoked"):
        kernel.require_license_feature(
            "kernel.repair.planner", tenant_id="tenant-revocation-test"
        )

 

def test_stored_revocations_fail_closed_without_trusted_revocation_key(tmp_path):
    license_verifier, revocation_verifier, license_doc, revocation_doc, cleared_doc = (
        _signed_documents()
    )
    database = tmp_path / "missing-revocation-key.sqlite3"
    first = Kernel(
        database,
        license_verifier=license_verifier,
        license_revocation_verifier=revocation_verifier,
    )
    first.install_license(license_doc, tenant_id="tenant-revocation-test")
    first.install_license_revocations(revocation_doc)
    first.close()

    restored = Kernel(database, license_verifier=license_verifier)
    with pytest.raises(
        PermissionError, match="revocation_verification_not_configured"
    ):
        restored.require_license_feature(
            "kernel.repair.planner", tenant_id="tenant-revocation-test"
        )

 

def test_newer_snapshot_cannot_unrevoke_a_license(tmp_path):
    license_verifier, revocation_verifier, license_doc, revocation_doc, cleared_doc = (
        _signed_documents()
    )
    kernel = Kernel(
        tmp_path / "monotonic-revocation.sqlite3",
        license_verifier=license_verifier,
        license_revocation_verifier=revocation_verifier,
    )
    kernel.install_license(license_doc, tenant_id="tenant-revocation-test")
    kernel.install_license_revocations(revocation_doc)

    with pytest.raises(PermissionError, match="revocation_list_rollback"):
        kernel.install_license_revocations(cleared_doc)
    with pytest.raises(PermissionError, match="license_revoked"):
        kernel.require_license_feature(
            "kernel.repair.planner", tenant_id="tenant-revocation-test"
        )

