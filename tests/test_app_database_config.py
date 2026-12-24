"""Tests for process-level API database configuration."""

from worldcore.app import configured_database_path


def test_database_path_defaults_to_local_development_location(monkeypatch, tmp_path):
    monkeypatch.delenv("WORLDCORE_DATABASE_PATH", raising=False)
    assert configured_database_path() == "data/worldcore.db"


def test_database_path_uses_service_manager_configuration(monkeypatch, tmp_path):
    configured = tmp_path / "state" / "worldcore.sqlite3"
    monkeypatch.setenv("WORLDCORE_DATABASE_PATH", str(configured))
    assert configured_database_path() == str(configured)
