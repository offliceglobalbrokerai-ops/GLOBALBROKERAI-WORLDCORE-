from __future__ import annotations

import pytest

from worldcore.project_workspace import ProjectWorkspaceStore


PROJECT_ID = "99999999-9999-4999-8999-999999999999"


def test_file_history_is_isolated_by_account_and_project_path(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    store.initialize("account-a", PROJECT_ID)
    store.write_text("account-a", PROJECT_ID, "src/main.py", "version one")
    store.write_text("account-a", PROJECT_ID, "src/main.py", "version two")

    history = store.list_versions("account-a", PROJECT_ID, "src/main.py")
    assert len(history["versions"]) == 1
    version_id = history["versions"][0]["version_id"]

    assert store.list_versions("account-b", PROJECT_ID, "src/main.py")["versions"] == []
    with pytest.raises(FileNotFoundError, match="version"):
        store.restore_version("account-b", PROJECT_ID, "src/main.py", version_id)

    assert store.list_versions("account-a", PROJECT_ID, "src/other.py")["versions"] == []
    with pytest.raises(FileNotFoundError, match="version"):
        store.restore_version("account-a", PROJECT_ID, "src/other.py", version_id)


def test_file_history_retains_at_most_fifty_versions(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    store.initialize("account-a", PROJECT_ID)
    store.write_text("account-a", PROJECT_ID, "notes.txt", "revision 0")

    for revision in range(1, 53):
        store.write_text(
            "account-a", PROJECT_ID, "notes.txt", f"revision {revision}"
        )

    history = store.list_versions("account-a", PROJECT_ID, "notes.txt")
    assert len(history["versions"]) == 50
    assert history["truncated"] is False


def test_restoring_a_version_preserves_the_current_content_as_history(tmp_path):
    store = ProjectWorkspaceStore(tmp_path / "workspaces")
    store.initialize("account-a", PROJECT_ID)
    store.write_text("account-a", PROJECT_ID, "notes.txt", "original")
    store.write_text("account-a", PROJECT_ID, "notes.txt", "edited")

    original_version = store.list_versions(
        "account-a", PROJECT_ID, "notes.txt"
    )["versions"][0]["version_id"]
    restored = store.restore_version(
        "account-a", PROJECT_ID, "notes.txt", original_version
    )

    assert restored["restored"] is True
    assert store.read_text("account-a", PROJECT_ID, "notes.txt")["content"] == "original"
    assert len(store.list_versions("account-a", PROJECT_ID, "notes.txt")["versions"]) == 2
