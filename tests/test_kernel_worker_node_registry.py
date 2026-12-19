import base64

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from worldcore.kernel.worker_node_registry import WorkerNodeError, WorkerNodeRegistry, _canonical


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def provision(registry, private_key):
    public = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    registry.provision(worker_id="worker-01", public_key=public,
                       capabilities=("cpu", "sandbox"),
                       allowed_task_types=("benchmark",))


def signed_response(challenge, private_key):
    body = {key: challenge[key] for key in
            ("schema_version", "worker_id", "nonce", "issued_at", "expires_at")}
    return base64.b64encode(private_key.sign(_canonical(body))).decode("ascii")


def test_worker_must_prove_possession_of_provisioned_key(tmp_path):
    clock = Clock()
    registry = WorkerNodeRegistry(tmp_path / "nodes.db", clock=clock)
    key = Ed25519PrivateKey.generate()
    provision(registry, key)
    challenge = registry.issue_challenge("worker-01")
    result = registry.authenticate(
        worker_id="worker-01", nonce=challenge["nonce"],
        signature_b64=signed_response(challenge, key),
    )
    assert result["authenticated"] is True
    assert result["allowed_task_types"] == ("benchmark",)


def test_invalid_signature_is_rejected(tmp_path):
    registry = WorkerNodeRegistry(tmp_path / "nodes.db")
    key = Ed25519PrivateKey.generate()
    provision(registry, key)
    challenge = registry.issue_challenge("worker-01")
    other = Ed25519PrivateKey.generate()
    with pytest.raises(WorkerNodeError, match="signature"):
        registry.authenticate(worker_id="worker-01", nonce=challenge["nonce"],
                              signature_b64=signed_response(challenge, other))


def test_challenge_is_one_time_and_cannot_be_replayed(tmp_path):
    registry = WorkerNodeRegistry(tmp_path / "nodes.db")
    key = Ed25519PrivateKey.generate()
    provision(registry, key)
    challenge = registry.issue_challenge("worker-01")
    signature = signed_response(challenge, key)
    registry.authenticate(worker_id="worker-01", nonce=challenge["nonce"],
                          signature_b64=signature)
    with pytest.raises(WorkerNodeError, match="consumed"):
        registry.authenticate(worker_id="worker-01", nonce=challenge["nonce"],
                              signature_b64=signature)


def test_expired_challenge_is_rejected(tmp_path):
    clock = Clock()
    registry = WorkerNodeRegistry(tmp_path / "nodes.db", clock=clock,
                                  challenge_ttl_seconds=5)
    key = Ed25519PrivateKey.generate()
    provision(registry, key)
    challenge = registry.issue_challenge("worker-01")
    clock.now += 6
    with pytest.raises(WorkerNodeError, match="expired"):
        registry.authenticate(worker_id="worker-01", nonce=challenge["nonce"],
                              signature_b64=signed_response(challenge, key))


def test_revoked_worker_cannot_get_new_challenge(tmp_path):
    registry = WorkerNodeRegistry(tmp_path / "nodes.db")
    key = Ed25519PrivateKey.generate()
    provision(registry, key)
    assert registry.revoke("worker-01") is True
    with pytest.raises(WorkerNodeError, match="active"):
        registry.issue_challenge("worker-01")


def test_identity_key_cannot_be_silently_replaced(tmp_path):
    registry = WorkerNodeRegistry(tmp_path / "nodes.db")
    provision(registry, Ed25519PrivateKey.generate())
    replacement = Ed25519PrivateKey.generate().public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    with pytest.raises(WorkerNodeError, match="rotation"):
        registry.provision(worker_id="worker-01", public_key=replacement,
                           capabilities=("cpu",), allowed_task_types=("benchmark",))
