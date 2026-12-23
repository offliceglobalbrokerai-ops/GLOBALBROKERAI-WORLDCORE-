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


def test_tenant_resource_snapshot_filters_by_tenant_and_redacts_audit(tmp_path):
    import json
    import sqlite3

    from worldcore.kernel_product.service import KernelProduct

    database = tmp_path / "tenant-kernel.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE kernel_executions (execution_id TEXT, tenant_id TEXT NOT NULL, "
            "module_id TEXT, status TEXT, created_at TEXT, priority INTEGER)"
        )
        connection.executemany(
            "INSERT INTO kernel_executions VALUES (?,?,?,?,?,?)",
            [("a", "tenant-a", "mod.a", "queued", "2026-01-01", 1),
             ("b", "tenant-b", "mod.b", "running", "2026-01-02", 2)],
        )
        connection.execute(
            "CREATE TABLE kernel_audit_log (audit_seq INTEGER, tenant_id TEXT NOT NULL, "
            "actor_id TEXT, action TEXT, payload TEXT, occurred_at TEXT)"
        )
        connection.execute(
            "INSERT INTO kernel_audit_log VALUES (1,'tenant-a','actor','created',?, '2026-01-01')",
            (json.dumps({"api_token": "do-not-show", "result": "ok"}),),
        )
    product = KernelProduct(database_path=database)
    workers = product.tenant_resource_snapshot("workers", "tenant-a")
    assert [row["execution_id"] for row in workers["records"]] == ["a"]
    audit = product.tenant_resource_snapshot("audit", "tenant-a")
    assert audit["records"][0]["payload"]["api_token"] == "[REDACTED]"


def test_tenant_resource_snapshot_fails_closed_without_tenant_column(tmp_path):
    import sqlite3
    import pytest

    from worldcore.kernel_product.service import KernelProduct

    database = tmp_path / "legacy-kernel.db"
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE kernel_executions (execution_id TEXT, status TEXT)")
    with pytest.raises(PermissionError, match="tenant isolation"):
        KernelProduct(database_path=database).tenant_resource_snapshot("workers", "tenant-a")


def test_tenant_scoped_snapshot_hides_unassigned_and_foreign_execution_records(tmp_path):
    import sqlite3
    from worldcore.kernel_product.service import KernelProduct

    database = tmp_path / "scoped.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE kernel_executions (execution_id TEXT, tenant_id TEXT, module_id TEXT, "
            "status TEXT, created_at TEXT)"
        )
        connection.executemany("INSERT INTO kernel_executions VALUES (?,?,?,?,?)", [
            ("one", "tenant-one", "module.one", "queued", "2026-01-01"),
            ("two", "tenant-two", "module.two", "running", "2026-01-02"),
        ])
        connection.execute(
            "CREATE TABLE kernel_audit_log (audit_seq INTEGER, event_id TEXT, actor_id TEXT, "
            "action TEXT, payload TEXT, occurred_at TEXT, previous_hash TEXT, entry_hash TEXT)"
        )
        connection.executemany(
            "INSERT INTO kernel_audit_log VALUES (?,?,?,?,?,?,?,?)",
            [(1, "e1", "a", "action", '{"tenant_id":"tenant-one"}', "2026-01-01", "0", "1"),
             (2, "e2", "b", "action", '{"tenant_id":"tenant-two"}', "2026-01-02", "1", "2")],
        )
        connection.execute(
            "CREATE TABLE kernel_events (event_id TEXT, event_name TEXT, payload TEXT, occurred_at TEXT)"
        )
        connection.execute("INSERT INTO kernel_events VALUES ('e','global.event','{}','2026-01-01')")
    product = KernelProduct(database_path=database)
    unassigned = product.database_snapshot(tenant_scope=True)
    assert unassigned["executions"] == []
    assert unassigned["audit"] == []
    assert unassigned["events"] == []
    scoped = product.database_snapshot(tenant_id="tenant-one", tenant_scope=True)
    assert [row["execution_id"] for row in scoped["executions"]] == ["one"]
    assert [row["event_id"] for row in scoped["audit"]] == ["e1"]
    assert scoped["audit_integrity"]["reason"] == "tenant_scoped_partial_chain"


def test_tenant_audit_snapshot_uses_signed_payload_tenant_key(tmp_path):
    import sqlite3
    from worldcore.kernel_product.service import KernelProduct

    database = tmp_path / "payload-tenant.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE kernel_audit_log (audit_seq INTEGER, event_id TEXT, actor_id TEXT, "
            "action TEXT, payload TEXT, occurred_at TEXT, previous_hash TEXT, entry_hash TEXT)"
        )
        connection.executemany(
            "INSERT INTO kernel_audit_log VALUES (?,?,?,?,?,?,?,?)",
            [(1, "e1", "a", "action", '{"tenant_id":"tenant-one"}', "2026-01-01", "0", "1"),
             (2, "e2", "b", "action", '{"tenant_id":"tenant-two"}', "2026-01-02", "1", "2")],
        )
    snapshot = KernelProduct(database_path=database).tenant_resource_snapshot("audit", "tenant-one")
    assert len(snapshot["records"]) == 1
    assert snapshot["records"][0]["event_id"] == "e1"
