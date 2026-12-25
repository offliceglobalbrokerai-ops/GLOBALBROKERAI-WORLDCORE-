"""Hardening regressions for kernel persistence and recovery."""


import pytest

from worldcore.kernel import Event, Kernel


def test_in_memory_kernel_store_uses_one_persistent_database_connection():
    kernel = Kernel(":memory:")
    kernel.register_module("memory.core", "1.0.0")
    assert [item.module_id for item in kernel.list_modules()] == ["memory.core"]
    assert kernel.store.integrity_check()["ok"] is True


def test_restore_registers_modules_independent_of_alphabetical_order(tmp_path):
    database = tmp_path / "restore-order.sqlite3"
    kernel = Kernel(database)
    kernel.register_module("z_base", "1.0.0")
    kernel.register_module("a_child", "1.0.0", ("z_base",))
    kernel.enable_module("z_base")
    kernel.enable_module("a_child")

    restored = Kernel(database)
    modules = {item.module_id: item for item in restored.list_modules()}
    assert modules["z_base"].state.value == "enabled"
    assert modules["a_child"].state.value == "enabled"


def test_restore_fails_closed_on_orphaned_capability_grant(tmp_path):
    database = tmp_path / "orphan-grant.sqlite3"
    kernel = Kernel(database)
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "INSERT INTO kernel_grants(module_id, capability) VALUES (?, ?)",
            ("missing_module", "files.read"),
        )

    with pytest.raises(RuntimeError, match="unknown module"):
        Kernel(database)


def test_audit_integrity_detects_event_journal_tampering(tmp_path):
    kernel = Kernel(tmp_path / "audit-event-tamper.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ('{"value":"tampered"}', event["event_id"]),
        )

    result = kernel.audit_integrity()
    assert result["ok"] is False
    assert result["reason"] == "event_audit_mismatch"


def test_append_event_rejects_existing_event_without_audit_record(tmp_path):
    kernel = Kernel(tmp_path / "orphan-event.sqlite3")
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """INSERT INTO kernel_events(event_id, event_name, payload, occurred_at)
               VALUES (?, ?, ?, ?)""",
            ("orphan-event", "kernel.test", "{}", "2026-01-01T00:00:00+00:00"),
        )

    with pytest.raises(RuntimeError, match="without its audit record"):
        kernel.record_event(
            "kernel.test", {}, event_id="orphan-event"
        )



def test_audit_corruption_blocks_future_event_writes(tmp_path):
    kernel = Kernel(tmp_path / "audit-write-fail-closed.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ('{"value":"tampered"}', event["event_id"]),
        )

    with pytest.raises(RuntimeError, match="integrity check failed"):
        kernel.record_event("kernel.test.next", {"value": "new"})



def test_kernel_database_rejects_newer_schema_version(tmp_path):
    import sqlite3

    database = tmp_path / "future-schema.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute("PRAGMA user_version = 99")
    connection.close()

    with pytest.raises(RuntimeError, match="newer than supported"):
        Kernel(database)


def test_kernel_startup_rejects_plugin_manifest_without_matching_module(tmp_path):
    database = tmp_path / "orphan-plugin-manifest.sqlite3"
    kernel = Kernel(database)
    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            """INSERT INTO kernel_plugin_manifests(plugin_id, version, description, permissions)
               VALUES (?, ?, ?, ?)""",
            ("orphan_plugin", "1.0.0", "test", "[]"),
        )
    with pytest.raises(RuntimeError, match="does not match"):
        Kernel(database)


def test_closed_kernel_store_rejects_reuse(tmp_path):
    kernel = Kernel(tmp_path / "closed-store.sqlite3")
    kernel.close()
    with pytest.raises(RuntimeError, match="kernel is closed"):
        kernel.list_modules()
    with pytest.raises(RuntimeError, match="store is closed"):
        kernel.store.list_modules()
    kernel.close()


def test_kernel_store_migrates_existing_database_to_schema_one(tmp_path):
    import sqlite3

    database = tmp_path / "schema-migration.sqlite3"
    connection = sqlite3.connect(database)
    connection.execute(
        """CREATE TABLE kernel_modules (
            module_id TEXT PRIMARY KEY, version TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('registered', 'enabled', 'disabled')),
            dependencies TEXT NOT NULL DEFAULT '[]'
        )"""
    )
    connection.commit()
    connection.close()

    kernel = Kernel(database)
    with kernel.store._lock, kernel.store._connect() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
        assert connection.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"


def test_kernel_online_backup_is_consistent_and_restorable(tmp_path):
    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "backups" / "kernel-copy.sqlite3"
    kernel = Kernel(source)
    kernel.register_module("backup_module", "1.0.0")
    kernel.record_event("kernel.backup.marker", {"safe": True})

    assert kernel.backup_to(destination) == destination
    restored = Kernel(destination)
    assert [item.module_id for item in restored.list_modules()] == ["backup_module"]
    assert restored.audit_integrity()["ok"] is True


def test_kernel_backup_refuses_to_overwrite_live_database(tmp_path):
    database = tmp_path / "same.sqlite3"
    kernel = Kernel(database)
    with pytest.raises(ValueError, match="differ"):
        kernel.backup_to(database)


def test_kernel_events_reject_secret_like_fields():
    from worldcore.kernel import Event

    with pytest.raises(ValueError, match="secret or credential"):
        Event("kernel.invalid", {"nested": {"access_token": "must-not-be-audited"}})


def test_kernel_backup_does_not_replace_an_existing_file(tmp_path):
    kernel = Kernel(tmp_path / "source-no-overwrite.sqlite3")
    destination = tmp_path / "existing-backup.sqlite3"
    destination.write_text("keep this file", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exists"):
        kernel.backup_to(destination)
    assert destination.read_text(encoding="utf-8") == "keep this file"



def test_closed_kernel_health_report_is_safe(tmp_path):
    kernel = Kernel(tmp_path / "closed-health.sqlite3")
    kernel.close()

    report = kernel.health.report()

    assert report["status"] == "degraded"
    assert report["ok"] is False
    assert report["checks"]["kernel"]["state"] == "closed"


def test_kernel_journal_reads_reject_closed_kernel(tmp_path):
    kernel = Kernel(tmp_path / "closed-journal.sqlite3")
    kernel.close()

    with pytest.raises(RuntimeError, match="kernel is closed"):
        kernel.list_events()
    with pytest.raises(RuntimeError, match="kernel is closed"):
        kernel.list_audit()
    with pytest.raises(RuntimeError, match="kernel is closed"):
        kernel.audit_integrity()



def test_kernel_config_reads_reject_closed_kernel(tmp_path):
    kernel = Kernel(tmp_path / "closed-config.sqlite3")
    kernel.close()

    with pytest.raises(RuntimeError, match="store is closed"):
        kernel.config.get("ui.theme")
    with pytest.raises(RuntimeError, match="store is closed"):
        kernel.config.list()



def test_backup_never_overwrites_path_created_during_backup(tmp_path, monkeypatch):
    import os

    kernel = Kernel(tmp_path / "source-race.sqlite3")
    destination = tmp_path / "raced-backup.sqlite3"
    original_link = os.link

    def create_destination_then_link(source, target):
        destination.write_text("created by another process", encoding="utf-8")
        return original_link(source, target)

    monkeypatch.setattr("worldcore.kernel.store.os.link", create_destination_then_link)
    with pytest.raises(FileExistsError):
        kernel.backup_to(destination)
    assert destination.read_text(encoding="utf-8") == "created by another process"


def test_audit_integrity_reports_non_finite_persisted_json(tmp_path):
    kernel = Kernel(tmp_path / "audit-nan.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ('{"value":NaN}', event["event_id"]),
        )
        connection.execute(
            "UPDATE kernel_audit_log SET payload = ? WHERE event_id = ?",
            ('{"value":NaN}', event["event_id"]),
        )

    result = kernel.audit_integrity()
    assert result["ok"] is False
    assert result["reason"] == "malformed_audit_payload"

    with pytest.raises(RuntimeError, match="integrity check failed"):
        kernel.record_event("kernel.test.next", {"value": "blocked"})


def test_audit_integrity_rejects_non_object_persisted_payload(tmp_path):
    kernel = Kernel(tmp_path / "audit-array.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            ("[]", event["event_id"]),
        )
        connection.execute(
            "UPDATE kernel_audit_log SET payload = ? WHERE event_id = ?",
            ("[]", event["event_id"]),
        )

    result = kernel.audit_integrity()
    assert result["ok"] is False
    assert result["reason"] == "malformed_audit_payload"


def test_audit_integrity_rejects_oversized_persisted_payload(tmp_path):
    kernel = Kernel(tmp_path / "audit-oversized.sqlite3")
    kernel.record_event("kernel.test.recorded", {"value": "original"})
    event = kernel.list_events()[0]
    oversized = '{"value":"' + ("x" * 65536) + '"}'

    with kernel.store._lock, kernel.store._connect() as connection:
        connection.execute(
            "UPDATE kernel_events SET payload = ? WHERE event_id = ?",
            (oversized, event["event_id"]),
        )
        connection.execute(
            "UPDATE kernel_audit_log SET payload = ? WHERE event_id = ?",
            (oversized, event["event_id"]),
        )

    result = kernel.audit_integrity()
    assert result["ok"] is False
    assert result["reason"] == "malformed_audit_payload"


def test_publish_committed_event_requires_validated_event(tmp_path):
    kernel = Kernel(tmp_path / "publish-event-validation.sqlite3")

    with pytest.raises(TypeError, match="validated Kernel Event"):
        kernel.publish_committed_event({"name": "kernel.fake"})

    with pytest.raises(TypeError, match="committed must be a boolean"):
        kernel.publish_committed_event(
            Event("kernel.valid"),
            committed=1,
        )



@pytest.mark.parametrize("metadata_field", ["event_name", "occurred_at"])
def test_audit_integrity_rejects_malformed_persisted_event_metadata(
    tmp_path, metadata_field
):
    kernel = Kernel(tmp_path / f"audit-metadata-{metadata_field}.sqlite3")
    kernel.record_event("kernel.test.recorded", {})
    event = kernel.list_events()[0]

    with kernel.store._lock, kernel.store._connect() as connection:
        if metadata_field == "event_name":
            connection.execute(
                "UPDATE kernel_events SET event_name = ? WHERE event_id = ?",
                ("INVALID EVENT NAME", event["event_id"]),
            )
            connection.execute(
                "UPDATE kernel_audit_log SET action = ? WHERE event_id = ?",
                ("INVALID EVENT NAME", event["event_id"]),
            )
        else:
            connection.execute(
                "UPDATE kernel_events SET occurred_at = ? WHERE event_id = ?",
                ("not-a-timezone-aware-timestamp", event["event_id"]),
            )
            connection.execute(
                "UPDATE kernel_audit_log SET occurred_at = ? WHERE event_id = ?",
                ("not-a-timezone-aware-timestamp", event["event_id"]),
            )

    result = kernel.audit_integrity()
    assert result["ok"] is False
    assert result["reason"] == "malformed_audit_metadata"



def test_direct_store_event_append_enforces_kernel_event_contract(tmp_path):
    kernel = Kernel(tmp_path / "direct-event-contract.sqlite3")

    with pytest.raises(ValueError, match="event name"):
        kernel.store.append_event(
            "event-1", "INVALID NAME", {}, "2026-01-01T00:00:00+00:00"
        )
    with pytest.raises(ValueError, match="secret or credential"):
        kernel.store.append_event(
            "event-2", "kernel.test.recorded", {"api_key": "secret"},
            "2026-01-01T00:00:00+00:00",
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        kernel.store.append_event(
            "event-3", "kernel.test.recorded", {}, "2026-01-01T00:00:00"
        )
    with pytest.raises(ValueError, match="actor_id"):
        kernel.store.append_event(
            "event-4", "kernel.test.recorded", {},
            "2026-01-01T00:00:00+00:00", actor_id="bad\nactor",
        )

    assert kernel.list_events() == []
    assert kernel.audit_integrity()["ok"] is True
