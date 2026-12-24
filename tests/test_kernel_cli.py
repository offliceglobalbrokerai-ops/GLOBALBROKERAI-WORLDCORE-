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
