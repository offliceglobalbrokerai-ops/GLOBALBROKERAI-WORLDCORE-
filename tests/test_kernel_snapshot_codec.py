"""AES-GCM recovery snapshot codec tests."""
import base64
import json

import pytest

from worldcore.kernel import Kernel, RepairHandler
from worldcore.kernel.snapshot_codec import KernelAeadSnapshotCodec


CONTEXT = {
    "plan_id": "plan-123",
    "operation": "module_dependency_reconciliation",
    "finding": "module_dependencies",
}


def test_aes_gcm_snapshot_round_trip_and_context_binding():
    codec = KernelAeadSnapshotCodec({"key-1": b"a" * 32}, active_key_id="key-1")
    snapshot = {"before": ["module-a", "module-b"], "enabled": False}

    encrypted = codec.seal(snapshot, CONTEXT)

    assert encrypted.startswith(b"OGSNAP1")
    assert b"module-a" not in encrypted
    assert codec.open(encrypted, CONTEXT) == snapshot
    wrong_context = {**CONTEXT, "plan_id": "another-plan"}
    with pytest.raises(ValueError, match="authentication failed"):
        codec.open(encrypted, wrong_context)


def test_aes_gcm_snapshot_rejects_ciphertext_tampering():
    codec = KernelAeadSnapshotCodec({"key-1": b"b" * 32}, active_key_id="key-1")
    encrypted = bytearray(codec.seal({"safe": True}, CONTEXT))
    encrypted[-1] ^= 1

    with pytest.raises(ValueError, match="authentication failed"):
        codec.open(bytes(encrypted), CONTEXT)


def test_aes_gcm_key_rotation_reads_old_key_and_seals_with_new_key():
    old = KernelAeadSnapshotCodec({"old-key": b"o" * 32}, active_key_id="old-key")
    old_envelope = old.seal({"version": 1}, CONTEXT)
    rotated = KernelAeadSnapshotCodec(
        {"old-key": b"o" * 32, "new-key": b"n" * 32},
        active_key_id="new-key",
    )

    assert rotated.open(old_envelope, CONTEXT) == {"version": 1}
    new_envelope = rotated.seal({"version": 2}, CONTEXT)
    key_length = new_envelope[len(b"OGSNAP1")]
    key_id = new_envelope[len(b"OGSNAP1") + 1:len(b"OGSNAP1") + 1 + key_length]
    assert key_id == b"new-key"
    assert rotated.open(new_envelope, CONTEXT) == {"version": 2}


def test_aes_gcm_snapshot_rejects_unknown_key_id():
    writer = KernelAeadSnapshotCodec({"retired": b"r" * 32}, active_key_id="retired")
    reader = KernelAeadSnapshotCodec({"current": b"c" * 32}, active_key_id="current")

    with pytest.raises(ValueError, match="key ID is not trusted"):
        reader.open(writer.seal({"safe": True}, CONTEXT), CONTEXT)


def test_environment_keyring_is_optional_but_must_be_complete(monkeypatch):
    monkeypatch.delenv("OMNIOGEN_RECOVERY_KEYS", raising=False)
    monkeypatch.delenv("OMNIOGEN_RECOVERY_ACTIVE_KEY_ID", raising=False)
    assert KernelAeadSnapshotCodec.from_environment() is None

    encoded_key = base64.urlsafe_b64encode(b"z" * 32).decode("ascii").rstrip("=")
    monkeypatch.setenv(
        "OMNIOGEN_RECOVERY_KEYS",
        json.dumps({"env-key": encoded_key}),
    )
    monkeypatch.setenv("OMNIOGEN_RECOVERY_ACTIVE_KEY_ID", "env-key")
    codec = KernelAeadSnapshotCodec.from_environment()

    assert codec is not None
    assert codec.open(codec.seal(None, CONTEXT), CONTEXT) is None


def test_environment_keyring_rejects_partial_or_invalid_configuration(monkeypatch):
    monkeypatch.setenv("OMNIOGEN_RECOVERY_KEYS", "{}")
    monkeypatch.delenv("OMNIOGEN_RECOVERY_ACTIVE_KEY_ID", raising=False)
    with pytest.raises(ValueError, match="both OMNIOGEN"):
        KernelAeadSnapshotCodec.from_environment()

    monkeypatch.setenv("OMNIOGEN_RECOVERY_ACTIVE_KEY_ID", "missing")
    with pytest.raises(ValueError, match="one to eight keys"):
        KernelAeadSnapshotCodec.from_environment()


@pytest.mark.parametrize("snapshot", [{"nan": float("nan")}, object()])
def test_aes_gcm_codec_rejects_invalid_snapshot_payloads(snapshot):
    codec = KernelAeadSnapshotCodec({"key-1": b"x" * 32}, active_key_id="key-1")
    with pytest.raises(ValueError, match="finite UTF-8 JSON"):
        codec.seal(snapshot, CONTEXT)


def test_aes_gcm_codec_accepts_empty_string_as_a_valid_json_snapshot():
    codec = KernelAeadSnapshotCodec({"key-1": b"x" * 32}, active_key_id="key-1")
    assert codec.open(codec.seal("", CONTEXT), CONTEXT) == ""


def test_kernel_loads_configured_recovery_keyring_from_environment(monkeypatch, tmp_path):
    encoded_key = base64.urlsafe_b64encode(b"m" * 32).decode("ascii").rstrip("=")
    monkeypatch.setenv(
        "OMNIOGEN_RECOVERY_KEYS",
        json.dumps({"runtime-key": encoded_key}),
    )
    monkeypatch.setenv("OMNIOGEN_RECOVERY_ACTIVE_KEY_ID", "runtime-key")

    kernel = Kernel(tmp_path / "recovery-codec-env.sqlite3")

    assert isinstance(kernel.repair_planner._snapshot_codec, KernelAeadSnapshotCodec)



def test_aes_gcm_codec_persists_and_restores_real_repair_snapshot(tmp_path):
    database = tmp_path / "omniogen-aes-gcm-repair.sqlite3"
    codec = KernelAeadSnapshotCodec({"runtime-key": b"q" * 32}, active_key_id="runtime-key")
    rollback_values = []
    handler = RepairHandler(
        backup=lambda _context: {"before": "sensitive-backup-marker"},
        apply=lambda _context: {"changed": True},
        verify=lambda _context: True,
        rollback=lambda snapshot, _context: rollback_values.append(snapshot["before"]),
    )
    kernel = Kernel(database, repair_snapshot_codec=codec)
    kernel.repair_planner.register_handler("module_dependency_reconciliation", handler)
    plan = kernel.repair_planner.create_plan({
        "status": "attention_required",
        "findings": [{
            "check": "module_dependencies",
            "severity": "high",
            "recommendation": "Review module dependency state.",
        }],
    })
    kernel.repair_planner.approve(
        plan["plan_id"], approver_id="operator-1", plan_digest=plan["plan_digest"],
    )

    applied = kernel.repair_planner.execute(
        plan["plan_id"], approver_id="operator-1",
    )

    assert applied["status"] == "applied"
    stored = kernel.store.get_repair_snapshot(plan["plan_id"])
    assert stored is not None
    assert b"sensitive-backup-marker" not in stored["ciphertext"]

    restarted = Kernel(database, repair_snapshot_codec=codec)
    restarted.repair_planner.register_handler("module_dependency_reconciliation", handler)
    rolled_back = restarted.repair_planner.rollback(
        plan["plan_id"], approver_id="operator-1",
    )

    assert rolled_back["status"] == "rolled_back"
    assert rollback_values == ["sensitive-backup-marker"]
