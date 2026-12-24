from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import stat

import pytest
from cryptography.hazmat.primitives import serialization

from tools.kernel_license_issuer import generate_keypair, issue_license
from worldcore.kernel.licensing import KernelLicenseVerifier


def _claims():
    now = datetime.now(timezone.utc).replace(microsecond=0)
    return {
        "license_id": "lic-test-0001",
        "product_id": "globalbrokerai.kernel",
        "edition": "professional",
        "issued_at": (now - timedelta(minutes=1)).isoformat(),
        "not_before": (now - timedelta(minutes=1)).isoformat(),
        "expires_at": (now + timedelta(days=30)).isoformat(),
        "customer_id": "customer-test",
        "tenant_id": "tenant-test",
        "features": ["kernel.repair.planner"],
    }


def test_generates_encrypted_private_key_and_public_manifest(tmp_path):
    private_path = tmp_path / "issuer.pem"
    manifest = generate_keypair(private_path, "release-test", "a-long-test-password")
    assert private_path.is_file()
    assert b"ENCRYPTED PRIVATE KEY" in private_path.read_bytes()
    assert manifest["algorithm"] == "Ed25519"
    if os.name == "posix":
        assert stat.S_IMODE(private_path.stat().st_mode) == 0o600


def test_issued_document_is_accepted_by_customer_verifier(tmp_path):
    private_path = tmp_path / "issuer.pem"
    manifest = generate_keypair(private_path, "release-test", "a-long-test-password")
    document = issue_license(
        _claims(),
        key_id="release-test",
        private_path=private_path,
        password="a-long-test-password",
    )
    public_key = __import__("base64").b64decode(manifest["public_key_base64"])
    result = KernelLicenseVerifier({"release-test": public_key}).verify(
        document, tenant_id="tenant-test"
    )
    assert result.valid is True
    assert result.allows("kernel.repair.planner") is True


def test_refuses_private_key_with_permissive_posix_mode(tmp_path):
    private_path = tmp_path / "issuer.pem"
    generate_keypair(private_path, "release-test", "a-long-test-password")
    if os.name == "posix":
        private_path.chmod(0o644)
        with pytest.raises(PermissionError):
            issue_license(
                _claims(),
                key_id="release-test",
                private_path=private_path,
                password="a-long-test-password",
            )


def test_refuses_symlinked_private_key(tmp_path):
    private_path = tmp_path / "issuer.pem"
    generate_keypair(private_path, "release-test", "a-long-test-password")
    alias = tmp_path / "issuer-alias.pem"
    alias.symlink_to(private_path)
    with pytest.raises(ValueError, match="non-symlink"):
        issue_license(
            _claims(),
            key_id="release-test",
            private_path=alias,
            password="a-long-test-password",
        )


def test_rejects_invalid_claims_before_issuing(tmp_path):
    private_path = tmp_path / "issuer.pem"
    generate_keypair(private_path, "release-test", "a-long-test-password")
    claims = _claims()
    claims["features"] = ["kernel repair planner"]
    with pytest.raises(ValueError, match="claims rejected"):
        issue_license(
            claims,
            key_id="release-test",
            private_path=private_path,
            password="a-long-test-password",
        )


def test_refuses_to_overwrite_existing_private_key(tmp_path):
    private_path = tmp_path / "issuer.pem"
    private_path.write_text("keep", encoding="utf-8")
    with pytest.raises(FileExistsError):
        generate_keypair(private_path, "release-test", "a-long-test-password")
    assert private_path.read_text(encoding="utf-8") == "keep"
