from fastapi.testclient import TestClient

from worldcore.app import create_app


def test_plugin_registration_is_metadata_only_and_permissions_default_deny(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "plugins.sqlite3"))
    response = client.post(
        "/plugins",
        json={
            "plugin_id": "sample-plugin",
            "version": "1.2.0",
            "description": "A declarative plugin",
            "permissions": ["filesystem.read", "network.http"],
        },
    )
    assert response.status_code == 201
    plugin = response.json()
    assert plugin["state"] == "registered"
    assert plugin["granted_permissions"] == []
    assert plugin["permissions"] == ["filesystem.read", "network.http"]


def test_plugin_lifecycle_and_explicit_permission_grant_revoke(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "plugins.sqlite3"))
    client.post(
        "/plugins",
        json={"plugin_id": "sample", "version": "1.0", "permissions": ["network.http"]},
    )
    enabled = client.post("/plugins/sample/enable")
    assert enabled.status_code == 200
    assert enabled.json()["state"] == "enabled"

    granted = client.post(
        "/plugins/sample/permissions/grant", json={"permission": "network.http"}
    )
    assert granted.status_code == 200
    assert granted.json()["granted_permissions"] == ["network.http"]

    revoked = client.post(
        "/plugins/sample/permissions/revoke", json={"permission": "network.http"}
    )
    assert revoked.status_code == 200
    assert revoked.json()["granted_permissions"] == []

    disabled = client.post("/plugins/sample/disable")
    assert disabled.status_code == 200
    assert disabled.json()["state"] == "disabled"


def test_plugin_validation_duplicate_and_unknown_operations(tmp_path) -> None:
    client = TestClient(create_app(tmp_path / "plugins.sqlite3"))
    invalid = client.post(
        "/plugins", json={"plugin_id": "../unsafe", "version": "1.0"}
    )
    assert invalid.status_code == 409
    payload = {"plugin_id": "safe-plugin", "version": "1.0"}
    assert client.post("/plugins", json=payload).status_code == 201
    assert client.post("/plugins", json=payload).status_code == 409
    assert client.post("/plugins/missing/enable").status_code == 404
    assert client.post(
        "/plugins/safe-plugin/permissions/grant", json={"permission": "network.http"}
    ).status_code == 400


def test_plugin_permission_gate_requires_enabled_state_and_explicit_grant(tmp_path) -> None:
    import pytest

    client = TestClient(create_app(tmp_path / "plugin-gate.sqlite3"))
    assert client.post(
        "/plugins",
        json={"plugin_id": "guarded-plugin", "version": "1.0.0", "permissions": ["storage.read"]},
    ).status_code == 201
    engine = client.app.state.plugin_engine

    with pytest.raises(PermissionError, match="not enabled"):
        engine.require_permission("guarded-plugin", "storage.read")
    engine.enable("guarded-plugin")
    with pytest.raises(PermissionError, match="not granted"):
        engine.require_permission("guarded-plugin", "storage.read")
    engine.grant_permission("guarded-plugin", "storage.read")
    assert engine.require_permission("guarded-plugin", "storage.read") is None
    with pytest.raises(PermissionError, match="not declared"):
        engine.require_permission("guarded-plugin", "network.http")


def test_plugin_lifecycle_and_permission_changes_are_audited_and_persisted(tmp_path) -> None:
    database = tmp_path / "plugin-audit.sqlite3"
    client = TestClient(create_app(database))
    created = client.post("/plugins", json={
        "plugin_id": "audited-plugin", "version": "2.0.0",
        "description": "Audited integration", "permissions": ["calendar.read"],
    })
    assert created.status_code == 201
    assert client.post("/plugins/audited-plugin/enable").status_code == 200
    assert client.post("/plugins/audited-plugin/permissions/grant", json={"permission": "calendar.read"}).status_code == 200
    assert client.post("/plugins/audited-plugin/permissions/revoke", json={"permission": "calendar.read"}).status_code == 200
    assert client.post("/plugins/audited-plugin/disable").status_code == 200

    events = client.get("/kernel/events?limit=100").json()["events"]
    plugin_events = [event for event in events if str(event["name"]).startswith("kernel.plugin.") and event["payload"].get("plugin_id") == "audited-plugin"]
    assert {event["name"] for event in plugin_events} >= {
        "kernel.plugin.registered", "kernel.plugin.enabled",
        "kernel.plugin.permission.granted", "kernel.plugin.permission.revoked",
        "kernel.plugin.disabled",
    }
    assert all(event.get("occurred_at") for event in plugin_events)

    restarted = TestClient(create_app(database))
    restored = restarted.get("/plugins").json()["plugins"]
    plugin = next(item for item in restored if item["plugin_id"] == "audited-plugin")
    assert plugin["state"] == "disabled"
    assert plugin["granted_permissions"] == []
    assert plugin["permissions"] == ["calendar.read"]
