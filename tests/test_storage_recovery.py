from worldcore.storage import LocalObjectStorage
from worldcore.storage_recovery import inspect_storage


def test_storage_scan_reports_healthy_objects(tmp_path):
    store = LocalObjectStorage(tmp_path / "objects.sqlite", tmp_path / "objects")
    created = store.create_object(
        tenant_id="org", owner_account_id="user", actor_id="user",
        filename="hello.txt", media_type="text/plain", data=b"hello",
    )
    report = inspect_storage(store)
    assert report.checked_objects == 1
    assert report.healthy_objects == 1
    assert report.issues == ()
    assert created["object_id"] not in report.quarantined_object_ids


def test_storage_scan_quarantines_corrupt_object_without_deleting_file(tmp_path):
    store = LocalObjectStorage(tmp_path / "objects.sqlite", tmp_path / "objects")
    created = store.create_object(
        tenant_id="org", owner_account_id="user", actor_id="user",
        filename="hello.txt", media_type="text/plain", data=b"hello",
    )
    with store._connect() as connection:
        key = connection.execute(
            "SELECT storage_key FROM stored_objects WHERE object_id=?",
            (created["object_id"],),
        ).fetchone()["storage_key"]
    target = store._object_path(key)
    target.write_bytes(b"tampered")
    report = inspect_storage(store, repair=True)
    assert created["object_id"] in report.quarantined_object_ids
    assert target.exists()
    with store._connect() as connection:
        state = connection.execute(
            "SELECT state FROM stored_objects WHERE object_id=?",
            (created["object_id"],),
        ).fetchone()["state"]
    assert state == "quarantined"


def test_storage_scan_reports_orphan_without_deleting(tmp_path):
    store = LocalObjectStorage(tmp_path / "objects.sqlite", tmp_path / "objects")
    orphan = store.root / "ab" / ("a" * 32)
    orphan.parent.mkdir()
    orphan.write_bytes(b"untracked")
    report = inspect_storage(store)
    assert "ab/" + "a" * 32 in report.orphan_storage_keys
    assert orphan.exists()
