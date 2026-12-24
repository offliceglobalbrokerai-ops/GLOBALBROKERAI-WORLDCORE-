from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from worldcore.app import create_app


def _setup(tmp_path):
    app = create_app(tmp_path / "omniogen.sqlite3")
    kernel = app.state.kernel
    kernel.register_module("mission-agent", "1.0.0")
    kernel.enable_module("mission-agent")
    kernel.grant_capability("mission-agent", "files.read")
    return app, TestClient(app)


def _create(client, **overrides):
    payload = {
        "module_id": "mission-agent",
        "purpose": "Read project files for a bounded task",
        "capabilities": ["files.read"],
        "forbidden_actions": ["delete"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 2,
        "max_cost_units": 5,
        "max_impact_units": 3,
    }
    payload.update(overrides)
    return client.post("/omniogen/missions", json=payload)


def test_mission_contract_persists_and_authorizes_with_budgets(tmp_path):
    app, client = _setup(tmp_path)
    created = _create(client)
    assert created.status_code == 201
    mission_id = created.json()["mission_id"]

    allowed = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read", "steps": 1, "cost_units": 2
    })
    assert allowed.status_code == 200
    assert allowed.json()["authorized"] is True
    assert allowed.json()["mission"]["used_steps"] == 1

    denied = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read", "steps": 2
    })
    assert denied.status_code == 403
    assert client.get(f"/omniogen/missions/{mission_id}").json()["used_steps"] == 1


def test_mission_contract_denies_unlisted_capability_and_forbidden_action(tmp_path):
    _app, client = _setup(tmp_path)
    mission_id = _create(client).json()["mission_id"]
    assert client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.write", "action": "write"
    }).status_code == 403
    assert client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "delete"
    }).status_code == 403


def test_mission_contract_rechecks_kernel_grant_and_revocation(tmp_path):
    app, client = _setup(tmp_path)
    mission_id = _create(client).json()["mission_id"]
    app.state.kernel.revoke_capability("mission-agent", "files.read")
    denied = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read"
    })
    assert denied.status_code == 403

    app.state.kernel.grant_capability("mission-agent", "files.read")
    assert client.post(f"/omniogen/missions/{mission_id}/revoke").json()["revoked"] is True
    assert client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read"
    }).status_code == 403


def test_mission_creation_requires_enabled_module_and_granted_capability(tmp_path):
    _app, client = _setup(tmp_path)
    denied = _create(client, capabilities=["files.write"])
    assert denied.status_code == 403
    assert _create(client, module_id="missing-agent").status_code == 409
