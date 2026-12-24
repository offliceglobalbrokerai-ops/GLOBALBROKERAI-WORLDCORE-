from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


class TenantFakeProvider:
    name = "tenant-local"

    def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
        return ProviderResponse(text=f"{model}:{prompt}", provider=self.name, model=model)


def _account(client: TestClient, email: str, name: str) -> dict[str, str]:
    password = "secure-password-long-123"
    registered = client.post("/auth/register", json={
        "email": email, "display_name": name, "password": password,
    })
    assert registered.status_code == 201
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _organization(client: TestClient, headers: dict[str, str], name: str) -> str:
    response = client.post("/organizations", headers=headers, json={"name": name})
    assert response.status_code == 201
    return response.json()["organization_id"]


def _mission_payload() -> dict[str, object]:
    return {
        "module_id": "worldcore.ai-runtime",
        "purpose": "Run a tenant-scoped bounded AI task",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 3,
        "max_cost_units": 0,
        "max_impact_units": 0,
    }


def test_tenant_mission_contract_is_scoped_and_governs_task_execution(tmp_path):
    orchestrator = AIOrchestrator()
    orchestrator.register_provider(TenantFakeProvider())
    client = TestClient(create_app(tmp_path / "tenant-missions.sqlite3", orchestrator))

    owner_a = _account(client, "a@example.com", "Owner A")
    owner_b = _account(client, "b@example.com", "Owner B")
    org_a = _organization(client, owner_a, "Company A")
    org_b = _organization(client, owner_b, "Company B")

    created = client.post(
        f"/organizations/{org_a}/omniogen/missions",
        headers=owner_a,
        json=_mission_payload(),
    )
    assert created.status_code == 201
    mission_id = created.json()["mission_id"]
    assert created.json()["tenant_id"] == org_a

    listed_a = client.get(f"/organizations/{org_a}/omniogen/missions", headers=owner_a)
    assert [item["mission_id"] for item in listed_a.json()["missions"]] == [mission_id]
    listed_b = client.get(f"/organizations/{org_b}/omniogen/missions", headers=owner_b)
    assert listed_b.json()["missions"] == []
    assert client.get(
        f"/organizations/{org_b}/omniogen/missions/{mission_id}", headers=owner_b
    ).status_code == 404

    cross_tenant_task = client.post(
        f"/organizations/{org_b}/tasks",
        headers=owner_b,
        json={
            "prompt": "must not cross tenant boundary",
            "provider": "tenant-local",
            "model": "small",
            "mission_contract_id": mission_id,
        },
    )
    assert cross_tenant_task.status_code == 403

    task = client.post(
        f"/organizations/{org_a}/tasks",
        headers=owner_a,
        json={
            "prompt": "tenant governed task",
            "provider": "tenant-local",
            "model": "small",
            "mission_contract_id": mission_id,
        },
    )
    assert task.status_code == 201
    completed = client.post(
        f"/organizations/{org_a}/tasks/{task.json()['task_id']}/run",
        headers=owner_a,
    )
    assert completed.status_code == 200
    assert completed.json()["status"] == "succeeded"

    second_task = client.post(
        f"/organizations/{org_a}/tasks",
        headers=owner_a,
        json={
            "prompt": "must be denied after budget exhaustion",
            "provider": "tenant-local",
            "model": "small",
            "mission_contract_id": mission_id,
        },
    )
    assert second_task.status_code == 201
    denied = client.post(
        f"/organizations/{org_a}/tasks/{second_task.json()['task_id']}/run",
        headers=owner_a,
    )
    assert denied.status_code == 403

    refreshed = client.get(
        f"/organizations/{org_a}/omniogen/missions/{mission_id}",
        headers=owner_a,
    )
    assert refreshed.json()["used_steps"] == 1

    tenant_evidence = client.get(
        f"/organizations/{org_a}/omniogen/missions/evidence",
        headers=owner_a,
    )
    assert tenant_evidence.status_code == 200
    assert tenant_evidence.json()["verification"]["valid"] is True
    assert any(item["mission_id"] == mission_id for item in tenant_evidence.json()["receipts"])
    assert any(item["event_type"] == "action.denied" for item in tenant_evidence.json()["receipts"])

    global_evidence = client.get("/omniogen/missions/evidence")
    assert global_evidence.status_code == 200
    assert all(item["mission_id"] != mission_id for item in global_evidence.json()["receipts"])


def test_tenant_ai_task_requires_a_tenant_scoped_mission(tmp_path):
    client = TestClient(create_app(tmp_path / "tenant-required.sqlite3"))
    owner = _account(client, "owner@example.com", "Owner")
    org_id = _organization(client, owner, "Company")
    response = client.post(
        f"/organizations/{org_id}/tasks",
        headers=owner,
        json={"prompt": "no contract", "provider": "local", "model": "small"},
    )
    assert response.status_code == 422
