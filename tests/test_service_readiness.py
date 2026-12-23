import sqlite3

from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.readiness import readiness_report, sqlite_readiness


def test_readiness_report_detects_missing_components(tmp_path):
    db = tmp_path / "ready.sqlite3"
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY)")
    connection.commit()
    connection.close()

    report = readiness_report(
        db,
        required_components=("database", "kernel"),
        available_components=("database",),
    )
    assert report["status"] == "not_ready"
    assert report["checks"]["application_components"]["missing"] == ["kernel"]
    assert report["checks"]["sqlite"]["ok"] is True


def test_sqlite_readiness_rejects_missing_and_symlink_paths(tmp_path):
    assert sqlite_readiness(tmp_path / "missing.sqlite3")["ok"] is False
    target = tmp_path / "target.sqlite3"
    sqlite3.connect(target).close()
    link = tmp_path / "link.sqlite3"
    link.symlink_to(target)
    assert sqlite_readiness(link)["ok"] is False


def test_live_and_ready_routes(tmp_path):
    db = tmp_path / "service.sqlite3"
    client = TestClient(create_app(database_path=db))

    live = client.get("/live")
    assert live.status_code == 200
    assert live.json() == {"status": "alive", "service": "worldcore"}

    ready = client.get("/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["checks"]["sqlite"]["ok"] is True
    assert body["checks"]["application_components"]["missing"] == []


def test_ready_route_reports_database_unavailable(tmp_path):
    db = tmp_path / "service.sqlite3"
    client = TestClient(create_app(database_path=db))
    db.unlink()
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_application_lifecycle_is_started_and_stopped_by_asgi_events(tmp_path):
    from fastapi.testclient import TestClient

    app = create_app(database_path=tmp_path / "lifecycle.sqlite3")
    with TestClient(app) as client:
        response = client.get("/system/lifecycle")
        assert response.status_code == 200
        body = response.json()
        assert body["state"] == "running"
        assert body["services"] == {
            "ai_core_one": "running",
            "kernel_worker_pool": "running",
        }
    assert app.state.lifecycle.snapshot()["state"] == "stopped"
