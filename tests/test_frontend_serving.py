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

def test_static_frontend_assets_remain_public_but_api_token_gate_is_preserved(
    tmp_path, monkeypatch
):
    frontend = tmp_path / "frontend"
    assets = frontend / "assets"
    assets.mkdir(parents=True)
    (frontend / "index.html").write_text("<html>UI</html>", encoding="utf-8")
    (assets / "app.js").write_text("window.worldcore = true;", encoding="utf-8")
    monkeypatch.setenv("WORLDCORE_FRONTEND_DIR", str(frontend))
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "operator-token-with-at-least-32-chars")

    app = create_app(tmp_path / "protected.sqlite3")
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/assets/app.js").status_code == 200
        assert client.get("/kernel/modules").status_code == 401
