import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.plugins.publisher_trust import PublisherTrustRegistry


def make_key():
    private = Ed25519PrivateKey.generate()
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return private, base64.b64encode(public).decode("ascii")


def test_publisher_key_requires_explicit_activation_and_verifies_exact_bytes(tmp_path):
    registry = PublisherTrustRegistry(tmp_path / "trust.sqlite")
    registry.register_publisher("acme", "Acme", "admin")
    private, public_b64 = make_key()
    registry.register_key("acme", "release-1", public_b64, "admin")
    package = b"immutable plugin archive bytes"
    signature = base64.b64encode(private.sign(package)).decode("ascii")
    with pytest.raises(PermissionError):
        registry.verify_package("acme", "release-1", package, signature)
    registry.activate_key("acme", "release-1", "reviewer")
    result = registry.verify_package("acme", "release-1", package, signature)
    assert result["algorithm"] == "Ed25519"
    assert result["publisher_id"] == "acme"


def test_modified_package_and_revoked_key_fail_closed(tmp_path):
    registry = PublisherTrustRegistry(tmp_path / "trust.sqlite")
    registry.register_publisher("acme", "Acme", "admin")
    private, public_b64 = make_key()
    registry.register_key("acme", "release-1", public_b64, "admin")
    registry.activate_key("acme", "release-1", "reviewer")
    package = b"original"
    signature = base64.b64encode(private.sign(package)).decode("ascii")
    with pytest.raises(PermissionError):
        registry.verify_package("acme", "release-1", b"modified", signature)
    registry.revoke_key("acme", "release-1", "security")
    with pytest.raises(PermissionError):
        registry.verify_package("acme", "release-1", package, signature)


def test_unknown_publisher_key_and_invalid_public_key_are_rejected(tmp_path):
    registry = PublisherTrustRegistry(tmp_path / "trust.sqlite")
    with pytest.raises(KeyError):
        registry.register_key("missing", "key-1", base64.b64encode(b"x" * 32).decode(), "admin")
    registry.register_publisher("acme", "Acme", "admin")
    with pytest.raises(ValueError):
        registry.register_key("acme", "key-1", base64.b64encode(b"short").decode(), "admin")


def test_memory_registry_persists_between_operations():
    registry = PublisherTrustRegistry(":memory:")
    registry.register_publisher("acme", "Acme", "admin")
    assert registry.get_publisher("acme")["display_name"] == "Acme"
