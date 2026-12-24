"""Product CLI tests for the WORLDCORE kernel."""
import json

from worldcore.kernel.cli import main


def _json(capsys):
    return json.loads(capsys.readouterr().out)


def test_kernel_cli_init_status_and_audit_verify(tmp_path, capsys):
    database = tmp_path / "nested" / "kernel.sqlite3"
    args = ["--database", str(database)]

    assert main([*args, "init"]) == 0
    initialized = _json(capsys)
    assert initialized["initialized"] is True
    assert initialized["health"]["status"] == "healthy"
    assert database.is_file()

    assert main([*args, "status"]) == 0
    status = _json(capsys)
    assert status["ok"] is True
    assert status["health"]["checks"]["execution"]["mode"] == "metadata_only"

    assert main([*args, "audit", "verify"]) == 0
    audit = _json(capsys)
    assert audit["audit"]["ok"] is True


def test_kernel_cli_reports_missing_database_without_creating_it(tmp_path, capsys):
    database = tmp_path / "missing.sqlite3"
    assert main(["--database", str(database), "status"]) == 2
    result = _json(capsys)
    assert result["error"] == "kernel_not_initialized"
    assert not database.exists()


def test_kernel_cli_lists_registered_module_metadata(tmp_path, capsys):
    database = tmp_path / "kernel.sqlite3"
    assert main(["--database", str(database), "init"]) == 0
    capsys.readouterr()

    from worldcore.kernel import Kernel
    kernel = Kernel(database)
    kernel.register_module("demo.module", "1.2.3")
    kernel.enable_module("demo.module")
    kernel.grant_capability("demo.module", "storage.read")

    assert main(["--database", str(database), "modules"]) == 0
    result = _json(capsys)
    assert result["count"] == 1
    assert result["modules"][0]["module_id"] == "demo.module"
    assert result["modules"][0]["state"] == "enabled"
    assert result["modules"][0]["capabilities"] == ["storage.read"]
