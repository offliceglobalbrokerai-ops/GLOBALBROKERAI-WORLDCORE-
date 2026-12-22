from __future__ import annotations

import pytest

from worldcore.omega.credentials import AgentCredentialStore, CredentialStoreError


def test_credentials_issue_persist_rotate_and_revoke(tmp_path):
    database = tmp_path / "private" / "credentials.sqlite3"
    events = []
    store = AgentCredentialStore(
        database, audit=lambda event, payload: events.append((event, payload))
    )
    first = store.issue("agent-a")
    assert len(first) == 32
    assert store.get("agent-a") == first
    assert store.generation("agent-a") == 1
    with pytest.raises(CredentialStoreError, match="already exists"):
        store.issue("agent-a")
    rotated = store.rotate("agent-a")
    assert len(rotated) == 32 and rotated != first
    assert store.get("agent-a") == rotated
    assert store.generation("agent-a") == 2
    restarted = AgentCredentialStore(database)
    assert restarted.get("agent-a") == rotated
    restarted.revoke("agent-a")
    with pytest.raises(CredentialStoreError, match="does not exist"):
        restarted.get("agent-a")
    assert [event for event, _ in events] == [
        "agent.credential.issue.requested", "agent.credential.issue.requested",
        "agent.credential.rotate.requested",
    ]


def test_credential_database_permissions_are_private(tmp_path):
    database = tmp_path / "credentials.sqlite3"
    AgentCredentialStore(database)
    assert database.stat().st_mode & 0o777 == 0o600
    assert database.parent.stat().st_mode & 0o777 == 0o700


def test_credential_store_rejects_symlink_database(tmp_path):
    target = tmp_path / "target.sqlite3"
    AgentCredentialStore(target)
    link = tmp_path / "credentials-link.sqlite3"
    link.symlink_to(target)
    with pytest.raises(CredentialStoreError, match="symlink"):
        AgentCredentialStore(link)


def test_credential_store_rejects_invalid_agent_identity(tmp_path):
    store = AgentCredentialStore(tmp_path / "credentials.sqlite3")
    with pytest.raises(ValueError, match="invalid agent identity"):
        store.issue("../agent")


def test_credential_rotation_requires_existing_key(tmp_path):
    store = AgentCredentialStore(tmp_path / "credentials.sqlite3")
    with pytest.raises(CredentialStoreError, match="does not exist"):
        store.rotate("unknown-agent")
