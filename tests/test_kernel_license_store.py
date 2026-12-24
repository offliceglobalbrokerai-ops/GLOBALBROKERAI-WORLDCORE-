import os

import pytest

from worldcore.kernel.license_store import LicenseDocumentStore


@pytest.fixture
def envelope():
    return {
        "key_id": "release-2026",
        "payload": {"license_id": "lic-001", "features": ["kernel.audit"]},
        "signature": "A" * 88,
    }


def test_save_load_round_trip_and_restrictive_permissions(tmp_path, envelope):
    path = tmp_path / "state" / "license.json"
    store = LicenseDocumentStore(path)
    store.save(envelope)
    assert store.load() == envelope
    if os.name == "posix":
        assert path.stat().st_mode & 0o777 == 0o600


def test_missing_license_returns_none(tmp_path):
    assert LicenseDocumentStore(tmp_path / "missing.json").load() is None


def test_rejects_malformed_envelopes(tmp_path):
    store = LicenseDocumentStore(tmp_path / "license.json")
    with pytest.raises(ValueError):
        store.save({"payload": {}})
    with pytest.raises(ValueError):
        store.save({
            "key_id": "release-2026", "payload": {},
            "signature": "x", "private_key": "must-not-be-stored",
        })


def test_rejects_symlink_for_read_write_and_delete(tmp_path, envelope):
    target = tmp_path / "target.json"
    target.write_text("{}")
    link = tmp_path / "license.json"
    try:
        link.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are unavailable")
    store = LicenseDocumentStore(link)
    with pytest.raises(ValueError):
        store.load()
    with pytest.raises(ValueError):
        store.save(envelope)
    with pytest.raises(ValueError):
        store.delete()
    assert target.read_text() == "{}"


def test_rejects_oversized_document(tmp_path):
    path = tmp_path / "license.json"
    path.write_text('{"key_id":"' + ("x" * 1_100_000) + '"}')
    with pytest.raises(ValueError):
        LicenseDocumentStore(path).load()


def test_delete_is_idempotent(tmp_path, envelope):
    store = LicenseDocumentStore(tmp_path / "license.json")
    assert store.delete() is False
    store.save(envelope)
    assert store.delete() is True
    assert store.delete() is False
