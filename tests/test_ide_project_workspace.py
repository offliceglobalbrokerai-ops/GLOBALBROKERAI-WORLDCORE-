from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.project_workspace import ProjectWorkspaceError, ProjectWorkspaceStore


def test_workspace_initializes_and_round_trips_utf8_text(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    store.initialize("account-a", "11111111-1111-4111-8111-111111111111")

    saved = store.write_text(
        "account-a",
        "11111111-1111-4111-8111-111111111111",
        "src/main.py",
        'print("Ahoj světe")\n',
    )
    loaded = store.read_text(
        "account-a",
        "11111111-1111-4111-8111-111111111111",
        "src/main.py",
    )
    listing = store.list_files("account-a", "11111111-1111-4111-8111-111111111111")

    assert saved["saved"] is True
    assert store.initialize("account-a", "11111111-1111-4111-8111-111111111111")["file_count"] == 1
    assert loaded["content"] == 'print("Ahoj světe")\n'
    assert listing["files"] == [{"path": "src/main.py", "size": len(loaded["content"].encode())}]
    assert str(tmp_path) not in str(listing)


@pytest.mark.parametrize(
    "path",
    [
        "../outside.txt",
        "/etc/passwd",
        "src/../escape",
        ".",
        "src//main.py",
        "src\\\\main.py",
        ".git/config",
        "C:/outside.txt",
    ],
)
def test_workspace_rejects_unsafe_paths(tmp_path, path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "22222222-2222-4222-8222-222222222222"
    store.initialize("account-a", project_id)

    with pytest.raises(ProjectWorkspaceError):
        store.write_text("account-a", project_id, path, "blocked")


def test_workspace_isolates_accounts_and_rejects_unknown_projects(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "33333333-3333-4333-8333-333333333333"
    store.initialize("account-a", project_id)
    store.write_text("account-a", project_id, "notes.txt", "private")

    store.initialize("account-b", project_id)
    assert store.list_files("account-b", project_id)["files"] == []
    with pytest.raises(FileNotFoundError):
        store.read_text("account-b", project_id, "notes.txt")


def test_workspace_enforces_text_file_size_limit(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "44444444-4444-4444-8444-444444444444"
    store.initialize("account-a", project_id)

    with pytest.raises(ProjectWorkspaceError, match="1 MB"):
        store.write_text("account-a", project_id, "large.txt", "x" * 1_000_001)


def _authenticated_client(database_path, email: str) -> TestClient:
    client = TestClient(create_app(database_path=database_path))
    registered = client.post(
        "/auth/register",
        json={
            "email": email,
            "display_name": "Workspace Owner",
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


def test_project_workspace_api_requires_ownership_and_supports_text_files(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    database = tmp_path / "workspace-api.sqlite3"
    owner = _authenticated_client(database, "workspace-owner@example.test")
    other = _authenticated_client(database, "workspace-other@example.test")

    created = owner.post(
        "/projects", json={"name": "Editor demo", "language": "Python"}
    )
    assert created.status_code == 201
    project_id = created.json()["project_id"]

    assert owner.post(f"/projects/{project_id}/workspace").status_code == 200
    saved = owner.put(
        f"/projects/{project_id}/files/content",
        json={"path": "src/app.py", "content": 'print("hello")\n'},
    )
    assert saved.status_code == 200
    assert owner.get(
        f"/projects/{project_id}/files/content", params={"path": "src/app.py"}
    ).json()["content"] == 'print("hello")\n'
    listed = owner.get(f"/projects/{project_id}/files")
    assert listed.json()["files"][0]["path"] == "src/app.py"

    assert other.get(f"/projects/{project_id}/files").status_code == 404
    assert other.post(f"/projects/{project_id}/workspace").status_code == 404


def test_project_workspace_api_rejects_traversal_and_unauthenticated_access(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = _authenticated_client(
        tmp_path / "workspace-api.sqlite3", "workspace-api@example.test"
    )
    created = client.post(
        "/projects", json={"name": "Path checks", "language": "Python"}
    )
    project_id = created.json()["project_id"]
    client.post(f"/projects/{project_id}/workspace")

    traversal = client.put(
        f"/projects/{project_id}/files/content",
        json={"path": "../outside.txt", "content": "blocked"},
    )
    assert traversal.status_code == 422

    anonymous = TestClient(create_app(database_path=tmp_path / "workspace-api.sqlite3"))
    assert anonymous.get(f"/projects/{project_id}/files").status_code == 401


def test_workspace_rejects_symlinked_parent_directories(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "55555555-5555-4555-8555-555555555555"
    store.initialize("account-a", project_id)
    workspace = store._workspace("account-a", project_id)
    outside = tmp_path / "outside"
    outside.mkdir()
    (workspace / "linked").symlink_to(outside, target_is_directory=True)

    with pytest.raises(ProjectWorkspaceError, match="Symbolic links"):
        store.write_text("account-a", project_id, "linked/escape.txt", "blocked")
    assert list(outside.iterdir()) == []



def test_omega_supervises_project_registry_and_workspace_services(tmp_path):
    application = create_app(database_path=tmp_path / "omega-workspace.sqlite3")

    assert application.state.omega._services["project_store"] is application.state.project_store
    assert (
        application.state.omega._services["project_workspace"]
        is application.state.project_workspace
    )



def test_workspace_renames_file_without_overwriting_existing_destination(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "66666666-6666-4666-8666-666666666666"
    store.initialize("account-a", project_id)
    store.write_text("account-a", project_id, "src/old.py", "old content")
    store.write_text("account-a", project_id, "src/current.py", "keep this")

    renamed = store.rename_file(
        "account-a", project_id, "src/old.py", "src/new.py"
    )
    assert renamed == {
        "source_path": "src/old.py",
        "path": "src/new.py",
        "renamed": True,
    }
    assert store.read_text("account-a", project_id, "src/new.py")["content"] == "old content"
    with pytest.raises(FileNotFoundError):
        store.read_text("account-a", project_id, "src/old.py")
    with pytest.raises(FileExistsError):
        store.rename_file("account-a", project_id, "src/new.py", "src/current.py")
    assert store.read_text("account-a", project_id, "src/current.py")["content"] == "keep this"


def test_workspace_deletes_only_regular_files(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "77777777-7777-4777-8777-777777777777"
    store.initialize("account-a", project_id)
    store.write_text("account-a", project_id, "notes.txt", "remove me")

    assert store.delete_file("account-a", project_id, "notes.txt") == {
        "path": "notes.txt",
        "deleted": True,
    }
    with pytest.raises(FileNotFoundError):
        store.read_text("account-a", project_id, "notes.txt")
    with pytest.raises(FileNotFoundError):
        store.delete_file("account-a", project_id, "missing.txt")


def test_workspace_rename_and_delete_reject_path_traversal(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "88888888-8888-4888-8888-888888888888"
    store.initialize("account-a", project_id)
    store.write_text("account-a", project_id, "safe.txt", "content")

    with pytest.raises(ProjectWorkspaceError):
        store.rename_file("account-a", project_id, "safe.txt", "../outside.txt")
    with pytest.raises(ProjectWorkspaceError):
        store.delete_file("account-a", project_id, "../safe.txt")



def test_project_file_rename_delete_api_is_authenticated_and_conflict_safe(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    owner = _authenticated_client(
        tmp_path / "rename-delete.sqlite3", "rename-owner@example.test"
    )
    other = _authenticated_client(
        tmp_path / "rename-delete.sqlite3", "rename-other@example.test"
    )
    created = owner.post(
        "/projects", json={"name": "File actions", "language": "Python"}
    )
    assert created.status_code == 201
    project_id = created.json()["project_id"]
    assert owner.post(f"/projects/{project_id}/workspace").status_code == 200
    for path, content in [("old.txt", "old"), ("taken.txt", "keep")]:
        response = owner.put(
            f"/projects/{project_id}/files/content",
            json={"path": path, "content": content},
        )
        assert response.status_code == 200

    conflict = owner.post(
        f"/projects/{project_id}/files/rename",
        json={"source_path": "old.txt", "destination_path": "taken.txt"},
    )
    assert conflict.status_code == 409
    assert owner.get(
        f"/projects/{project_id}/files/content", params={"path": "taken.txt"}
    ).json()["content"] == "keep"

    renamed = owner.post(
        f"/projects/{project_id}/files/rename",
        json={"source_path": "old.txt", "destination_path": "new.txt"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["path"] == "new.txt"
    assert other.delete(
        f"/projects/{project_id}/files/content", params={"path": "new.txt"}
    ).status_code == 404

    deleted = owner.delete(
        f"/projects/{project_id}/files/content", params={"path": "new.txt"}
    )
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True



def test_workspace_keeps_file_revisions_and_restores_previous_content(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "99999999-9999-4999-8999-999999999999"
    store.initialize("account-a", project_id)
    store.write_text("account-a", project_id, "src/app.py", "version one")
    store.write_text("account-a", project_id, "src/app.py", "version two")

    history = store.list_versions("account-a", project_id, "src/app.py")
    assert len(history["versions"]) == 1
    saved_version = history["versions"][0]
    assert saved_version["path"] == "src/app.py"

    restored = store.restore_version(
        "account-a", project_id, "src/app.py", saved_version["version_id"]
    )
    assert restored["restored"] is True
    assert store.read_text("account-a", project_id, "src/app.py")["content"] == "version one"
    assert len(store.list_versions("account-a", project_id, "src/app.py")["versions"]) == 2


def test_workspace_file_history_isolated_between_accounts(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    store.initialize("account-a", project_id)
    store.initialize("account-b", project_id)
    store.write_text("account-a", project_id, "private.txt", "first")
    store.write_text("account-a", project_id, "private.txt", "second")

    assert store.list_versions("account-b", project_id, "private.txt")["versions"] == []
    with pytest.raises(FileNotFoundError):
        store.restore_version(
            "account-b", project_id, "private.txt",
            store.list_versions("account-a", project_id, "private.txt")["versions"][0]["version_id"],
        )


def test_workspace_history_rejects_invalid_version_and_path_traversal(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    store.initialize("account-a", project_id)
    with pytest.raises(ProjectWorkspaceError):
        store.list_versions("account-a", project_id, "../outside.txt")
    with pytest.raises(ProjectWorkspaceError):
        store.restore_version("account-a", project_id, "safe.txt", "not-a-uuid")



def test_project_file_history_and_restore_api_require_project_ownership(tmp_path, monkeypatch):
    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    owner = _authenticated_client(
        tmp_path / "history-api.sqlite3", "history-owner@example.test"
    )
    other = _authenticated_client(
        tmp_path / "history-api.sqlite3", "history-other@example.test"
    )
    created = owner.post(
        "/projects", json={"name": "History", "language": "Python"}
    )
    project_id = created.json()["project_id"]
    assert owner.post(f"/projects/{project_id}/workspace").status_code == 200
    for content in ("original", "updated"):
        response = owner.put(
            f"/projects/{project_id}/files/content",
            json={"path": "main.py", "content": content},
        )
        assert response.status_code == 200

    history = owner.get(
        f"/projects/{project_id}/files/history", params={"path": "main.py"}
    )
    assert history.status_code == 200
    version = history.json()["versions"][0]["version_id"]
    assert other.get(
        f"/projects/{project_id}/files/history", params={"path": "main.py"}
    ).status_code == 404

    restored = owner.post(
        f"/projects/{project_id}/files/restore",
        json={"path": "main.py", "version_id": version},
    )
    assert restored.status_code == 200
    assert owner.get(
        f"/projects/{project_id}/files/content", params={"path": "main.py"}
    ).json()["content"] == "original"



def test_workspace_retains_at_most_fifty_revisions_per_file(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    project_id = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"
    store.initialize("account-a", project_id)
    store.write_text("account-a", project_id, "history.txt", "revision 0")
    for revision in range(1, 53):
        store.write_text("account-a", project_id, "history.txt", f"revision {revision}")

    history = store.list_versions("account-a", project_id, "history.txt")
    assert len(history["versions"]) == 50
    assert history["truncated"] is True
