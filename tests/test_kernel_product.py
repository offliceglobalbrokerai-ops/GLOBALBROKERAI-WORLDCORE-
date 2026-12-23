from worldcore.kernel_product.service import KernelProduct

def test_kernel_product_reports_existing_components(tmp_path):
    (tmp_path / "runtime.py").write_text("# runtime", encoding="utf-8")
    report = KernelProduct(tmp_path).status()
    assert report["product"] == "GLOBALBROKERAI Kernel Core"
    assert report["components_expected"] == 8
    assert report["components_present"] == 1
    assert report["status"] == "incomplete"
    assert report["execution_enabled"] is False
    assert report["sandbox_verified"] is False

def test_kernel_product_does_not_execute_components(tmp_path):
    report = KernelProduct(tmp_path).status()
    assert all(not item["present"] for item in report["components"])
    assert report["execution_enabled"] is False

def test_database_snapshot_redacts_nested_credentials_and_preserves_audit_check(tmp_path):
    import json
    import sqlite3

    database = tmp_path / "kernel.db"
    with sqlite3.connect(database) as connection:
        connection.executescript(
            """
            CREATE TABLE kernel_events (
                event_id TEXT, event_name TEXT, payload TEXT, occurred_at TEXT
            );
            CREATE TABLE kernel_audit_log (
                audit_seq INTEGER, event_id TEXT, actor_id TEXT, action TEXT,
                payload TEXT, occurred_at TEXT, previous_hash TEXT, entry_hash TEXT
            );
            """
        )
        connection.execute(
            "INSERT INTO kernel_events VALUES (?, ?, ?, ?)",
            ("e1", "config.updated", json.dumps({
                "api_token": "do-not-show",
                "nested": {"password": "also-secret", "label": "visible"},
            }), "2026-01-01T00:00:00Z"),
        )
    snapshot = KernelProduct(tmp_path, database).database_snapshot()
    payload = snapshot["events"][0]["payload"]
    assert payload["api_token"] == "[REDACTED]"
    assert payload["nested"]["password"] == "[REDACTED]"
    assert payload["nested"]["label"] == "visible"
    assert snapshot["audit_integrity"]["ok"] is True

