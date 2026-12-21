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



def test_streamed_object_upload_is_chunked_and_verifiable(tmp_path):
    import asyncio

    store = make_storage(tmp_path, max_bytes=32)

    async def chunks():
        yield b"first-"
        yield b"second-"
        yield b"third"

    created = asyncio.run(store.create_object_stream(
        tenant_id="org-stream", owner_account_id="user-stream", actor_id="user-stream",
        filename="stream.txt", media_type="text/plain", chunks=chunks(),
    ))
    metadata, payload = store.read_object(
        tenant_id="org-stream", actor_id="user-stream", object_id=created["object_id"]
    )
    assert metadata["size_bytes"] == len(b"first-second-third")
    assert payload == b"first-second-third"


def test_streamed_upload_over_limit_is_failed_and_not_visible(tmp_path):
    import asyncio

    from worldcore.storage import StorageLimitExceeded

    store = make_storage(tmp_path, max_bytes=4)

    async def chunks():
        yield b"123"
        yield b"456"

    try:
        asyncio.run(store.create_object_stream(
            tenant_id="org-stream", owner_account_id="user-stream", actor_id="user-stream",
            filename="too-large.txt", media_type="text/plain", chunks=chunks(),
        ))
    except StorageLimitExceeded:
        pass
    else:
        raise AssertionError("Oversized upload should fail")

    assert store.list_objects(tenant_id="org-stream", actor_id="user-stream") == []
    with store._connect() as connection:
        row = connection.execute(
            "SELECT state FROM stored_objects WHERE tenant_id=?",
            ("org-stream",),
        ).fetchone()
    assert row["state"] == "failed"

def test_open_object_stream_yields_bounded_chunks_and_supports_empty_file(tmp_path):
    store = make_storage(tmp_path, max_bytes=256 * 1024)
    payload = b"0123456789" * 20000
    created = store.create_object(
        tenant_id="org-stream-download", owner_account_id="user-a", actor_id="user-a",
        filename="large.bin", media_type="application/octet-stream", data=payload,
    )
    metadata, chunks = store.open_object_stream(
        tenant_id="org-stream-download", actor_id="user-a",
        object_id=created["object_id"], chunk_size=4096,
    )
    blocks = list(chunks)
    assert metadata["size_bytes"] == len(payload)
    assert all(0 < len(block) <= 4096 for block in blocks)
    assert b"".join(blocks) == payload

    empty = store.create_object(
        tenant_id="org-stream-download", owner_account_id="user-a", actor_id="user-a",
        filename="empty.bin", media_type="application/octet-stream", data=b"",
    )
    empty_metadata, empty_chunks = store.open_object_stream(
        tenant_id="org-stream-download", actor_id="user-a",
        object_id=empty["object_id"],
    )
    assert empty_metadata["size_bytes"] == 0
    assert list(empty_chunks) == []


def test_open_object_stream_rejects_tampered_content_and_cross_tenant(tmp_path):
    store = make_storage(tmp_path)
    created = store.create_object(
        tenant_id="org-owner", owner_account_id="user-a", actor_id="user-a",
        filename="private.bin", media_type="application/octet-stream", data=b"verified",
    )
    with pytest.raises(ObjectNotFound):
        store.open_object_stream(
            tenant_id="org-other", actor_id="user-b", object_id=created["object_id"],
        )
    with store._connect() as connection:
        key = connection.execute(
            "SELECT storage_key FROM stored_objects WHERE object_id=?",
            (created["object_id"],),
        ).fetchone()["storage_key"]
    store._object_path(key).write_bytes(b"tampered")
    with pytest.raises(StorageIntegrityError):
        store.open_object_stream(
            tenant_id="org-owner", actor_id="user-a", object_id=created["object_id"],
        )



def test_object_acl_grants_and_revokes_read_write_delete(tmp_path):
    store = make_storage(tmp_path)
    created = store.create_object(
        tenant_id="org-acl", owner_account_id="owner", actor_id="owner",
        filename="acl.txt", media_type="text/plain", data=b"v1",
    )
    oid = created["object_id"]
    with pytest.raises(ObjectNotFound):
        store.read_object(tenant_id="org-acl", actor_id="guest", object_id=oid)

    store.grant_permission(
        tenant_id="org-acl", actor_id="owner", actor_role="admin",
        object_id=oid, principal_id="guest", permission="read",
    )
    _, payload = store.read_object(
        tenant_id="org-acl", actor_id="guest", object_id=oid,
    )
    assert payload == b"v1"
    with pytest.raises(ObjectNotFound):
        store.delete_object(tenant_id="org-acl", actor_id="guest", object_id=oid)

    store.grant_permission(
        tenant_id="org-acl", actor_id="owner", actor_role="admin",
        object_id=oid, principal_id="guest", permission="delete",
    )
    assert store.delete_object(
        tenant_id="org-acl", actor_id="guest", object_id=oid,
    )


def test_object_acl_is_tenant_bound_and_revoke_takes_effect(tmp_path):
    store = make_storage(tmp_path)
    created = store.create_object(
        tenant_id="org-acl-a", owner_account_id="owner", actor_id="owner",
        filename="acl.txt", media_type="text/plain", data=b"v1",
    )
    oid = created["object_id"]
    store.grant_permission(
        tenant_id="org-acl-a", actor_id="owner", actor_role="admin",
        object_id=oid, principal_id="guest", permission="read",
    )
    with pytest.raises(ObjectNotFound):
        store.read_object(tenant_id="org-acl-b", actor_id="guest", object_id=oid)
    assert store.revoke_permission(
        tenant_id="org-acl-a", actor_id="owner", actor_role="admin",
        object_id=oid, principal_id="guest", permission="read",
    )
    with pytest.raises(ObjectNotFound):
        store.read_object(tenant_id="org-acl-a", actor_id="guest", object_id=oid)
