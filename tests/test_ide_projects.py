from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.project_store import ProjectStore


def test_project_store_creates_and_lists_local_metadata(tmp_path):
    store = ProjectStore(tmp_path / "projects.sqlite3")
    created = store.create_project(
        name="Website refresh",
        description="Company website",
        language="TypeScript",
        framework="React",
    )

    assert created["project_id"]
    assert created["workspace_id"] == "local"
    assert created["status"] == "planned"
    assert created["language"] == "TypeScript"
    assert [item["project_id"] for item in store.list_projects()] == [created["project_id"]]
    assert store.get_project(created["project_id"]) == created


def test_project_store_rejects_duplicate_names_case_insensitively(tmp_path):
    store = ProjectStore(tmp_path / "projects.sqlite3")
    store.create_project(name="Portal", language="Python")

    with pytest.raises(ValueError, match="already exists"):
        store.create_project(name="portal", language="Python")


def test_project_store_separates_workspaces(tmp_path):
    store = ProjectStore(tmp_path / "projects.sqlite3")
    local = store.create_project(name="Portal", language="Python", workspace_id="local")
    team = store.create_project(name="Portal", language="Python", workspace_id="team-a")

    assert local["project_id"] != team["project_id"]
    assert len(store.list_projects(workspace_id="local")) == 1
    assert len(store.list_projects(workspace_id="team-a")) == 1
    assert store.get_project(team["project_id"], workspace_id="local") is None


def test_project_store_validates_input_and_limit(tmp_path):
    store = ProjectStore(tmp_path / "projects.sqlite3")

    with pytest.raises(ValueError, match="name is required"):
        store.create_project(name=" ", language="Python")
    with pytest.raises(ValueError, match="limit"):
        store.list_projects(limit=0)


def _client(database_path, monkeypatch, email="owner@example.test"):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(database_path=database_path))
    registered = client.post(
        "/auth/register",
        json={
            "email": email,
            "display_name": "IDE Owner",
            "password": "Secure-test-password-2026",
        },
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/auth/login",
        json={"email": email, "password": "Secure-test-password-2026"},
    )
    assert logged_in.status_code == 200
    client.headers.update({"Authorization": f"Bearer {logged_in.json()['access_token']}"})
    return client


def test_ide_project_api_creates_lists_and_reads_metadata(tmp_path, monkeypatch):
    client = _client(tmp_path / "ide-projects.sqlite3", monkeypatch)
    payload = {
        "name": "Customer portal",
        "description": "First local IDE project",
        "language": "TypeScript",
        "framework": "React",
    }

    created = client.post("/projects", json=payload)
    assert created.status_code == 201
    project = created.json()
    assert project["name"] == payload["name"]
    assert project["status"] == "planned"
    assert project["workspace_id"] == client.get("/auth/me").json()["user_id"]

    listed = client.get("/projects")
    assert listed.status_code == 200
    assert listed.json()["projects"][0]["project_id"] == project["project_id"]

    detail = client.get(f"/projects/{project['project_id']}")
    assert detail.status_code == 200
    assert detail.json() == project


def test_ide_project_api_rejects_duplicate_and_unknown_project(tmp_path, monkeypatch):
    client = _client(tmp_path / "ide-projects.sqlite3", monkeypatch)
    payload = {"name": "Duplicate", "language": "Python"}

    assert client.post("/projects", json=payload).status_code == 201
    duplicate = client.post("/projects", json=payload)
    assert duplicate.status_code == 409
    invalid = client.post("/projects", json={"name": " ", "language": "Python"})
    assert invalid.status_code == 422
    missing = client.get("/projects/not-a-project")
    malformed = client.get("/projects/" + "x" * 100)
    assert missing.status_code == 404
    assert malformed.status_code == 404


def test_ide_project_creation_does_not_create_project_directories(tmp_path, monkeypatch):
    database = tmp_path / "ide-projects.sqlite3"
    client = _client(database, monkeypatch)

    response = client.post(
        "/projects",
        json={"name": "Metadata only", "language": "Python", "framework": "FastAPI"},
    )

    assert response.status_code == 201
    assert database.is_file()
    assert list(tmp_path.iterdir()) == [database]



def test_ide_project_api_requires_account_session(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(database_path=tmp_path / "ide-projects.sqlite3"))

    assert client.get("/projects").status_code == 401
    created = client.post(
        "/projects", json={"name": "Private", "language": "Python"}
    )
    assert created.status_code == 401


def test_ide_project_api_isolates_projects_between_accounts(tmp_path, monkeypatch):
    database = tmp_path / "shared-ide-projects.sqlite3"
    owner = _client(database, monkeypatch, "owner@example.test")
    other = _client(database, monkeypatch, "other@example.test")
    created = owner.post(
        "/projects", json={"name": "Private portal", "language": "TypeScript"}
    )
    assert created.status_code == 201
    project_id = created.json()["project_id"]

    assert other.get("/projects").json()["projects"] == []
    assert other.get(f"/projects/{project_id}").status_code == 404
    assert owner.get(f"/projects/{project_id}").status_code == 200


def test_project_account_session_works_when_global_api_token_is_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "global-admin-token")
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(database_path=tmp_path / "ide-projects.sqlite3"))
    email = "account-with-global-token@example.test"
    registered = client.post(
        "/auth/register",
        json={
            "email": email,
            "display_name": "Private IDE",
            "password": "Secure-test-password-2026",
        },
    )
    assert registered.status_code == 201
    logged_in = client.post(
        "/auth/login",
        json={"email": email, "password": "Secure-test-password-2026"},
    )
    assert logged_in.status_code == 200
    client.headers.update({"Authorization": f"Bearer {logged_in.json()['access_token']}"})

    assert client.get("/projects").status_code == 200
