from datetime import datetime, timezone

from worldcore.kernel_product.desktop import _execution_lease_state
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

def test_database_snapshot_exposes_worker_heartbeat_without_sensitive_fields(tmp_path):
    import sqlite3

    database = tmp_path / "workers.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """CREATE TABLE kernel_executions (
                execution_id TEXT, module_id TEXT, status TEXT, priority INTEGER,
                created_at TEXT, updated_at TEXT, heartbeat_at TEXT,
                lease_expires_at TEXT, error_code TEXT, tenant_id TEXT,
                owner_token TEXT, request_hash TEXT, result TEXT
            )"""
        )
        connection.execute(
            """INSERT INTO kernel_executions VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )""",
            (
                "exec-1", "module-a", "running", 4, "2026-12-23T10:00:00Z",
                "2026-12-23T10:01:00Z", "2026-12-23T10:01:00Z",
                "2026-12-23T10:02:00Z", None, "tenant-private",
                "lease-secret", "request-private", '{"private":"result"}',
            ),
        )

    snapshot = KernelProduct(tmp_path, database).database_snapshot()
    worker = snapshot["executions"][0]
    assert worker["execution_id"] == "exec-1"
    assert worker["status"] == "running"
    assert worker["priority"] == 4
    assert worker["heartbeat_at"] == "2026-12-23T10:01:00Z"
    assert worker["lease_expires_at"] == "2026-12-23T10:02:00Z"
    assert "tenant_id" not in worker
    assert "owner_token" not in worker
    assert "request_hash" not in worker
    assert "result" not in worker

def test_database_snapshot_supports_legacy_execution_schema(tmp_path):
    import sqlite3

    database = tmp_path / "legacy-workers.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """CREATE TABLE kernel_executions (
                execution_id TEXT, module_id TEXT, status TEXT,
                created_at TEXT, updated_at TEXT
            )"""
        )
        connection.execute(
            "INSERT INTO kernel_executions VALUES (?, ?, ?, ?, ?)",
            ("legacy-1", "module-legacy", "queued", "2026-01-01T00:00:00Z",
             "2026-01-01T00:00:00Z"),
        )

    snapshot = KernelProduct(tmp_path, database).database_snapshot()
    worker = snapshot["executions"][0]
    assert worker["execution_id"] == "legacy-1"
    assert worker["status"] == "queued"
    assert worker["priority"] == 0
    assert worker["heartbeat_at"] is None
    assert worker["lease_expires_at"] is None
    assert worker["error_code"] is None

def test_worker_lease_state_uses_explicit_timezone_and_never_guesses(tmp_path):
    now = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
    assert _execution_lease_state(
        {"status": "running", "lease_expires_at": "2026-12-23T12:01:00+00:00"},
        now=now,
    ) == "VALID"
    assert _execution_lease_state(
        {"status": "running", "lease_expires_at": "2026-12-23T11:59:00Z"},
        now=now,
    ) == "EXPIRED"
    assert _execution_lease_state(
        {"status": "running", "lease_expires_at": "not-a-date"},
        now=now,
    ) == "UNKNOWN"
    assert _execution_lease_state(
        {"status": "running", "lease_expires_at": "2026-12-23T12:30:00"},
        now=now,
    ) == "UNKNOWN"
    assert _execution_lease_state(
        {"status": "queued", "lease_expires_at": None},
        now=now,
    ) == "—"

