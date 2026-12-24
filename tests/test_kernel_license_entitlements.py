"""Kernel runtime integration tests for commercial feature entitlements."""

from base64 import b64encode
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.kernel import Kernel, KernelLicenseVerifier
from worldcore.kernel.licensing import canonical_license_payload


def _signed_license():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    payload = {
        "license_id": "license-runtime-test",
        "product_id": "globalbrokerai.kernel",
        "edition": "professional",
        "issued_at": (now - timedelta(minutes=1)).isoformat(),
        "not_before": (now - timedelta(minutes=1)).isoformat(),
        "expires_at": (now + timedelta(days=10)).isoformat(),
        "customer_id": "customer-runtime-test",
        "tenant_id": "tenant-runtime-test",
        "features": ["kernel.repair.planner"],
    }
    signature = private.sign(canonical_license_payload(payload))
    document = {
        "key_id": "runtime-test-key",
        "payload": payload,
        "signature": b64encode(signature).decode("ascii"),
    }
    return KernelLicenseVerifier({"runtime-test-key": public}), document


def test_kernel_installs_and_enforces_signed_feature_license(tmp_path):
    verifier, document = _signed_license()
    kernel = Kernel(tmp_path / "license-runtime.sqlite3", license_verifier=verifier)

    result = kernel.install_license(document, tenant_id="tenant-runtime-test")

    assert result.valid is True
    kernel.require_license_feature(
        "kernel.repair.planner", tenant_id="tenant-runtime-test"
    )
    with pytest.raises(PermissionError, match="feature_not_licensed"):
        kernel.require_license_feature(
            "kernel.execution.remote", tenant_id="tenant-runtime-test"
        )


def test_kernel_restores_license_document_after_restart(tmp_path):
    database = tmp_path / "license-restart.sqlite3"
    verifier, document = _signed_license()
    first = Kernel(database, license_verifier=verifier)
    first.install_license(document, tenant_id="tenant-runtime-test")
    first.close()

    restored = Kernel(database, license_verifier=verifier)
    restored.require_license_feature(
        "kernel.repair.planner", tenant_id="tenant-runtime-test"
    )


def test_kernel_rejects_invalid_license_without_persisting_it(tmp_path):
    verifier, document = _signed_license()
    document["payload"]["edition"] = "tampered"
    kernel = Kernel(tmp_path / "license-invalid.sqlite3", license_verifier=verifier)

    with pytest.raises(PermissionError, match="invalid_signature"):
        kernel.install_license(document, tenant_id="tenant-runtime-test")

    assert kernel.config.get("kernel.license.document") is None


def test_paid_feature_fails_closed_without_verifier(tmp_path):
    kernel = Kernel(tmp_path / "license-unconfigured.sqlite3")

    with pytest.raises(PermissionError, match="license_verification_not_configured"):
        kernel.require_license_feature("kernel.repair.planner")


def test_tenant_scoped_license_does_not_authorize_another_tenant(tmp_path):
    verifier, document = _signed_license()
    kernel = Kernel(tmp_path / "license-tenant.sqlite3", license_verifier=verifier)
    kernel.install_license(document, tenant_id="tenant-runtime-test")

    with pytest.raises(PermissionError, match="tenant_scope_mismatch"):
        kernel.require_license_feature(
            "kernel.repair.planner", tenant_id="tenant-other"
        )


def test_installed_entitlement_isolated_from_caller_mutation(tmp_path):
    verifier, document = _signed_license()
    kernel = Kernel(tmp_path / "license-copy.sqlite3", license_verifier=verifier)
    kernel.install_license(document, tenant_id="tenant-runtime-test")

    document["payload"]["features"] = []

    kernel.require_license_feature(
        "kernel.repair.planner", tenant_id="tenant-runtime-test"
    )
