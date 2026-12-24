"""Tests for the standalone kernel command-line interface."""
import json

from worldcore.kernel.cli import main


def test_kernel_cli_initializes_and_reports_health(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    initialized = json.loads(capsys.readouterr().out)
    assert initialized["initialized"] is True
    assert initialized["ok"] is True
    assert database.is_file()

    assert main(["--database", str(database), "status"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["status"] == "healthy"
    assert status["ok"] is True


def test_kernel_cli_lists_modules_and_checks_audit(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()
    assert main(["--database", str(database), "modules"]) == 0
    assert json.loads(capsys.readouterr().out) == []
    assert main(["--database", str(database), "audit"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_kernel_cli_backup_and_restore_create_independent_database(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    restored = tmp_path / "restored.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()
    assert main(["--database", str(database), "backup", str(backup)]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert main([
        "--database", str(database), "restore", str(backup),
        "--destination", str(restored),
    ]) == 0
    assert json.loads(capsys.readouterr().out)["restored"] is True
    assert main(["--database", str(restored), "status"]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_kernel_cli_refuses_restore_over_existing_database(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    backup = tmp_path / "backup.sqlite3"
    destination = tmp_path / "existing.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()
    assert main(["--database", str(database), "backup", str(backup)]) == 0
    capsys.readouterr()
    destination.write_text("preserve", encoding="utf-8")
    assert main([
        "--database", str(database), "restore", str(backup),
        "--destination", str(destination),
    ]) == 2
    assert destination.read_text(encoding="utf-8") == "preserve"
    assert "FileExistsError" in capsys.readouterr().err

def test_kernel_cli_manages_module_lifecycle_and_capabilities(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"

    assert main(["--database", str(database), "register", "module.demo", "1.2.0"]) == 0
    registered = json.loads(capsys.readouterr().out)
    assert registered["module_id"] == "module.demo"
    assert registered["state"] == "registered"

    assert main(["--database", str(database), "grant", "module.demo", "demo.read"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is True

    assert main(["--database", str(database), "enable", "module.demo"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "enabled"

    assert main(["--database", str(database), "disable", "module.demo"]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "disabled"

    assert main(["--database", str(database), "revoke", "module.demo", "demo.read"]) == 0
    assert json.loads(capsys.readouterr().out)["changed"] is True

    assert main(["--database", str(database), "unregister", "module.demo"]) == 0
    assert json.loads(capsys.readouterr().out)["module_id"] == "module.demo"
    assert main(["--database", str(database), "modules"]) == 0
    assert json.loads(capsys.readouterr().out) == []



def test_kernel_cli_reports_unknown_module_without_traceback(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()

    assert main(["--database", str(database), "enable", "missing.module"]) == 2
    error = capsys.readouterr().err
    assert "KeyError" in error
    assert "unknown module" in error
    assert "Traceback" not in error


def test_kernel_cli_install_creates_private_verified_instance(tmp_path, capsys):
    import os
    import stat

    database = tmp_path / "private-kernel" / "data" / "kernel.sqlite3"
    assert main(["--database", str(database), "install"]) == 0
    result = json.loads(capsys.readouterr().out)

    assert result["installed"] is True
    assert result["ok"] is True
    assert database.is_file()
    if os.name == "posix":
        assert stat.S_IMODE(database.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(database.parent.parent.stat().st_mode) == 0o700
        assert stat.S_IMODE(database.stat().st_mode) == 0o600


def test_kernel_cli_install_refuses_existing_database(tmp_path, capsys):
    database = tmp_path / "private-kernel" / "kernel.sqlite3"
    database.parent.mkdir(mode=0o700)
    database.write_bytes(b"keep existing data")

    assert main(["--database", str(database), "install"]) == 2
    assert database.read_bytes() == b"keep existing data"
    assert "FileExistsError" in capsys.readouterr().err


def test_kernel_cli_install_refuses_symlink_database_directory(tmp_path, capsys):
    import pytest

    real_directory = tmp_path / "real"
    real_directory.mkdir(mode=0o700)
    linked_directory = tmp_path / "linked"
    try:
        linked_directory.symlink_to(real_directory, target_is_directory=True)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"symbolic links are unavailable: {exc}")

    database = linked_directory / "kernel.sqlite3"
    assert main(["--database", str(database), "install"]) == 2
    assert not (real_directory / "kernel.sqlite3").exists()
    assert "symbolic link" in capsys.readouterr().err



def test_kernel_cli_install_reserves_database_with_private_mode_before_sqlite_open(
    tmp_path, capsys, monkeypatch
):
    import os
    import stat
    import worldcore.kernel.cli as cli

    database = tmp_path / "private-kernel" / "kernel.sqlite3"
    original_store = cli.KernelStore
    observed_modes = []

    class InspectingStore(original_store):
        def __init__(self, path):
            if os.name == "posix":
                observed_modes.append(stat.S_IMODE(path.stat().st_mode))
            super().__init__(path)

    monkeypatch.setattr(cli, "KernelStore", InspectingStore)
    assert cli.main(["--database", str(database), "install"]) == 0
    assert json.loads(capsys.readouterr().out)["installed"] is True
    if os.name == "posix":
        assert observed_modes == [0o600]


def test_kernel_cli_doctor_reports_health_database_and_audit(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()

    assert main(["--database", str(database), "doctor"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is True
    assert report["health"]["ok"] is True
    assert report["database_integrity"]["ok"] is True
    assert report["database_integrity"]["integrity"] == "ok"
    assert report["database_integrity"]["foreign_key_errors"] == 0
    assert report["audit_integrity"]["ok"] is True


def test_kernel_cli_doctor_returns_nonzero_when_database_integrity_fails(
    tmp_path, capsys, monkeypatch
):
    import worldcore.kernel.cli as cli

    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()
    original = cli.KernelStore.integrity_check

    def failed_integrity_check(store):
        report = original(store)
        return {**report, "ok": False, "integrity": "simulated failure"}

    monkeypatch.setattr(cli.KernelStore, "integrity_check", failed_integrity_check)
    assert main(["--database", str(database), "doctor"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["ok"] is False
    assert report["database_integrity"]["integrity"] == "simulated failure"


def test_kernel_cli_upgrade_reports_schema_backup_and_integrity(tmp_path, capsys, monkeypatch):
    from worldcore.kernel.store import KernelStore

    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()
    monkeypatch.setattr(KernelStore, "SCHEMA_VERSION", 3)

    assert main(["--database", str(database), "upgrade"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["upgraded"] is True
    assert report["schema_version"] == 3
    assert report["migration_backup"]
    assert report["database_integrity"]["ok"] is True
    assert report["audit_integrity"]["ok"] is True
