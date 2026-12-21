import pytest

from worldcore.storage import (
    LocalObjectStorage,
    ObjectNotFound,
    StorageIntegrityError,
)


def make_storage(tmp_path, *, max_bytes=1024):
    return LocalObjectStorage(
        tmp_path / "worldcore.sqlite",
        tmp_path / "objects",
        max_object_bytes=max_bytes,
    )


def test_object_lifecycle_is_scoped_to_exact_tenant(tmp_path):
    store = make_storage(tmp_path)
    object_a = store.create_object(
        tenant_id="org-a", owner_account_id="user-a", actor_id="user-a",
        filename="report.txt", media_type="text/plain", data=b"tenant A",
    )
    object_b = store.create_object(
        tenant_id="org-b", owner_account_id="user-b", actor_id="user-b",
        filename="report.txt", media_type="text/plain", data=b"tenant B",
    )
    local = store.create_object(
        tenant_id=None, owner_account_id="local-user", actor_id="local-user",
        filename="local.txt", media_type="text/plain", data=b"local",
    )

    assert [row["object_id"] for row in store.list_objects(tenant_id="org-a", actor_id="user-a")] == [
        object_a["object_id"]
    ]
    assert [row["object_id"] for row in store.list_objects(tenant_id="org-b", actor_id="user-b")] == [
        object_b["object_id"]
    ]
    assert [row["object_id"] for row in store.list_objects(tenant_id=None, actor_id="local-user")] == [
        local["object_id"]
    ]

    with pytest.raises(ObjectNotFound):
        store.read_object(tenant_id="org-a", actor_id="user-a", object_id=object_b["object_id"])
    with pytest.raises(ObjectNotFound):
        store.delete_object(tenant_id="org-a", actor_id="user-a", object_id=object_b["object_id"])

    metadata, payload = store.read_object(
        tenant_id="org-a", actor_id="user-a", object_id=object_a["object_id"]
    )
    assert metadata["tenant_id"] == "org-a"
    assert payload == b"tenant A"


def test_object_rejects_path_like_filename_and_oversized_data(tmp_path):
    store = make_storage(tmp_path, max_bytes=4)
    with pytest.raises(ValueError):
        store.create_object(
            tenant_id="org-a", owner_account_id="user-a", actor_id="user-a",
            filename="../secret.txt", media_type="text/plain", data=b"x",
        )
    with pytest.raises(ValueError):
        store.create_object(
            tenant_id="org-a", owner_account_id="user-a", actor_id="user-a",
            filename="large.txt", media_type="text/plain", data=b"12345",
        )
    assert store.list_objects(tenant_id="org-a", actor_id="user-a") == []


def test_object_detects_tampered_bytes(tmp_path):
    store = make_storage(tmp_path)
    created = store.create_object(
        tenant_id="org-a", owner_account_id="user-a", actor_id="user-a",
        filename="data.bin", media_type="application/octet-stream", data=b"original",
    )
    storage_key = None
    with store._connect() as connection:
        storage_key = connection.execute(
            "SELECT storage_key FROM stored_objects WHERE object_id=?",
            (created["object_id"],),
        ).fetchone()["storage_key"]
    target = store._object_path(storage_key)
    target.write_bytes(b"tampered")

    with pytest.raises(StorageIntegrityError):
        store.read_object(tenant_id="org-a", actor_id="user-a", object_id=created["object_id"])


def test_object_rejects_symlinked_object_file(tmp_path):
    store = make_storage(tmp_path)
    created = store.create_object(
        tenant_id="org-a", owner_account_id="user-a", actor_id="user-a",
        filename="data.bin", media_type="application/octet-stream", data=b"payload",
    )
    with store._connect() as connection:
        storage_key = connection.execute(
            "SELECT storage_key FROM stored_objects WHERE object_id=?",
            (created["object_id"],),
        ).fetchone()["storage_key"]
    target = store._object_path(storage_key)
    replacement = tmp_path / "outside.bin"
    replacement.write_bytes(b"payload")
    target.unlink()
    try:
        target.symlink_to(replacement)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable on this platform")

    with pytest.raises(StorageIntegrityError):
        store.read_object(tenant_id="org-a", actor_id="user-a", object_id=created["object_id"])


def test_delete_keeps_tombstone_and_hides_object(tmp_path):
    store = make_storage(tmp_path)
    created = store.create_object(
        tenant_id="org-a", owner_account_id="user-a", actor_id="user-a",
        filename="remove.txt", media_type="text/plain", data=b"remove me",
    )
    assert store.delete_object(
        tenant_id="org-a", actor_id="user-a", object_id=created["object_id"]
    )
    assert store.list_objects(tenant_id="org-a", actor_id="user-a") == []
    with pytest.raises(ObjectNotFound):
        store.read_object(tenant_id="org-a", actor_id="user-a", object_id=created["object_id"])
    with store._connect() as connection:
        row = connection.execute(
            "SELECT state FROM stored_objects WHERE object_id=?",
            (created["object_id"],),
        ).fetchone()
    assert row["state"] == "deleted"



def test_in_memory_database_keeps_metadata_between_operations(tmp_path):
    store = LocalObjectStorage(":memory:", tmp_path / "memory-objects")
    created = store.create_object(
        tenant_id="org-memory", owner_account_id="user-memory", actor_id="user-memory",
        filename="memory.txt", media_type="text/plain", data=b"memory payload",
    )
    metadata, payload = store.read_object(
        tenant_id="org-memory", actor_id="user-memory", object_id=created["object_id"]
    )
    assert metadata["object_id"] == created["object_id"]
    assert payload == b"memory payload"
