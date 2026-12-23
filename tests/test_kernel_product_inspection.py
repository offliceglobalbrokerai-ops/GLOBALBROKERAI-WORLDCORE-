from worldcore.kernel.store import KernelStore
from worldcore.kernel_product.service import KernelProduct


def test_database_snapshot_reads_existing_kernel_store_without_mutation(tmp_path):
    database = tmp_path / "kernel.db"
    store = KernelStore(database)
    store.save_module("sample.module", "1.0.0", "registered", ())
    store.save_grant("sample.module", "inspect")
    store.append_event(
        "event-1",
        "kernel.test.created",
        {"source": "unit-test"},
        "2026-12-23T20:00:00+00:00",
        actor_id="test-suite",
    )

    before = database.stat().st_size
    snapshot = KernelProduct(database_path=database).database_snapshot()
    after = database.stat().st_size

    assert snapshot["available"] is True
    assert snapshot["counts"]["modules"] == 1
    assert snapshot["counts"]["grants"] == 1
    assert snapshot["counts"]["events"] == 1
    assert snapshot["modules"][0]["module_id"] == "sample.module"
    assert snapshot["grants"][0]["capability"] == "inspect"
    assert snapshot["events"][0]["name"] == "kernel.test.created"
    assert snapshot["audit_integrity"]["ok"] is True
    assert before == after


def test_database_snapshot_does_not_create_missing_database(tmp_path):
    database = tmp_path / "missing" / "kernel.db"
    snapshot = KernelProduct(database_path=database).database_snapshot()

    assert snapshot["available"] is False
    assert snapshot["reason"] == "database_file_not_found"
    assert not database.exists()
