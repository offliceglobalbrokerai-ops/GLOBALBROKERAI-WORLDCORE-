"""Production frontend serving integration tests."""

import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_configured_frontend_is_served_on_same_origin_without_shadowing_api(
    tmp_path, monkeypatch
):
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "index.html").write_text(
        "<!doctype html><html><body>WORLDCORE UI</body></html>",
        encoding="utf-8",
    )
    monkeypatch.setenv("WORLDCORE_FRONTEND_DIR", str(frontend))

    app = create_app(tmp_path / "worldcore.sqlite3")
    with TestClient(app) as client:
        page = client.get("/")
        assert page.status_code == 200
        assert "WORLDCORE UI" in page.text

        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "service": "worldcore"}


def test_configured_frontend_directory_must_contain_index_html(tmp_path, monkeypatch):
    missing = tmp_path / "missing-frontend"
    missing.mkdir()
    monkeypatch.setenv("WORLDCORE_FRONTEND_DIR", str(missing))

    with pytest.raises(RuntimeError, match="WORLDCORE_FRONTEND_DIR"):
        create_app(tmp_path / "worldcore.sqlite3")
