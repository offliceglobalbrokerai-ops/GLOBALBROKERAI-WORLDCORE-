import sqlite3
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from worldcore.ai.orchestrator import AIOrchestrator
from worldcore.ai.providers import ProviderResponse
from worldcore.app import create_app


def _mission(client, **overrides):
    payload = {
        "module_id": "worldcore.ai-runtime",
        "purpose": "Assess bounded action impact",
        "capabilities": ["ai.execute"],
        "forbidden_actions": ["delete", "financial_transfer"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 3,
        "max_cost_units": 10,
        "max_impact_units": 10,
    }
    payload.update(overrides)
    response = client.post("/omniogen/missions", json=payload)
    assert response.status_code == 201
    return response.json()


def _plan(mission_id, **overrides):
    payload = {
        "mission_id": mission_id,
        "action": "ai.task.execute",
        "target": "ollama:small",
        "capability": "ai.execute",
        "estimated_steps": 1,
        "estimated_cost_units": 0,
        "estimated_impact_units": 0,
        "reversibility": "reversible",
        "external_side_effect": False,
        "data_sensitivity": "internal",
        "context": {"task_prompt": "approved task"},
    }
    payload.update(overrides)
    return payload


def test_impact_preview_is_side_effect_free_and_records_evidence(tmp_path):
    app = create_app(tmp_path / "impact-safe.sqlite3")
    client = TestClient(app)
    mission = _mission(client)

    result = client.post("/omniogen/impact-preview", json=_plan(mission["mission_id"]))
    assert result.status_code == 200
    assert result.json()["decision"] == "allow"
    assert len(result.json()["plan_hash"]) == 64
    assert result.json()["risk"] == "low"
    assert result.json()["budget_consumed"] is False
    assert result.json()["execution_started"] is False

    current = client.get(f"/omniogen/missions/{mission['mission_id']}").json()
    assert current["used_steps"] == 0
    assert current["used_cost_units"] == 0
    assert current["used_impact_units"] == 0
    evidence = client.get("/omniogen/missions/evidence").json()
    assert any(item["event_type"] == "impact.preview" for item in evidence["receipts"])
    assert "approved task" not in str(evidence["receipts"])
    assert evidence["verification"]["valid"] is True
    with sqlite3.connect(tmp_path / "impact-safe.sqlite3") as db:
        stored_plan = db.execute(
            "SELECT plan_json FROM omniogen_impact_previews WHERE mission_id=?",
            (mission["mission_id"],),
        ).fetchone()[0]
    assert "approved task" not in stored_plan
    assert "context_sha256" in stored_plan


def test_impact_preview_requires_approval_for_external_or_irreversible_actions(tmp_path):
    client = TestClient(create_app(tmp_path / "impact-approval.sqlite3"))
    mission = _mission(client)
    result = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], external_side_effect=True, reversibility="irreversible"
    ))
    assert result.status_code == 200
    assert result.json()["decision"] == "approval_required"
    assert result.json()["approval_required"] is True
    assert result.json()["risk"] in {"high", "critical"}
    assert "external_side_effect" in result.json()["risk_factors"]
    assert "irreversible_action" in result.json()["risk_factors"]
    assert result.json()["execution_started"] is False
    current = client.get(f"/omniogen/missions/{mission['mission_id']}").json()
    assert current["used_steps"] == 0
    assert current["used_cost_units"] == 0
    assert current["used_impact_units"] == 0


def test_impact_preview_blocks_missing_capability_forbidden_action_and_budget_overrun(tmp_path):
    client = TestClient(create_app(tmp_path / "impact-block.sqlite3"))
    mission = _mission(client)

    missing = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], capability="files.write"
    ))
    assert missing.json()["decision"] == "block"
    assert "capability_not_in_mission" in missing.json()["reasons"]

    forbidden = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], action="delete"
    ))
    assert forbidden.json()["decision"] == "block"
    assert "action_explicitly_forbidden" in forbidden.json()["reasons"]

    over_budget = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], estimated_cost_units=11
    ))
    assert over_budget.json()["decision"] == "block"
    assert "cost_budget_exceeded" in over_budget.json()["reasons"]

    unsupported = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], action="unknown.operation"
    ))
    assert unsupported.json()["decision"] == "block"
    assert "action_not_supported_by_generic_preview" in unsupported.json()["reasons"]

    unknown_provider = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], target="provider-not-registered:small"
    ))
    assert unknown_provider.json()["decision"] == "block"
    assert "provider_not_available" in unknown_provider.json()["reasons"]

    missing_prompt = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], context={}
    ))
    assert missing_prompt.status_code == 422

    oversized_context = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], context={"task_prompt": "approved task", **{f"key-{i}": i for i in range(31)}}
    ))
    assert oversized_context.json()["decision"] == "block"
    assert "context_key_limit_exceeded" in oversized_context.json()["reasons"]


def test_impact_preview_blocks_critical_action_class(tmp_path):
    client = TestClient(create_app(tmp_path / "impact-critical.sqlite3"))
    mission = _mission(client, forbidden_actions=[])
    result = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], action="financial_transfer"
    ))
    assert result.json()["decision"] == "block"
    assert "critical_action_requires_separate_specialized_workflow" in result.json()["reasons"]


def test_execution_gate_stops_remote_provider_before_dispatch(tmp_path):
    calls = []

    class RemoteProvider:
        name = "remote-provider"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            calls.append(prompt)
            return ProviderResponse(text="must not run", provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(RemoteProvider())
    client = TestClient(create_app(tmp_path / "impact-gate.sqlite3", orchestrator))
    mission = _mission(client, max_steps=1)
    task = client.post("/tasks", json={
        "prompt": "sensitive operation", "provider": "remote-provider", "model": "small",
        "mission_contract_id": mission["mission_id"],
    })
    assert task.status_code == 201

    denied = client.post(f"/tasks/{task.json()['task_id']}/run")
    assert denied.status_code == 403
    assert calls == []
    current = client.get(f"/omniogen/missions/{mission['mission_id']}").json()
    assert current["used_steps"] == 0
    assert client.get("/tasks/" + task.json()["task_id"]).json()["status"] == "queued"
    evidence = client.get("/omniogen/missions/evidence").json()
    assert any(item["event_type"] == "action.denied" for item in evidence["receipts"])
    assert evidence["verification"]["valid"] is True


def _account(client: TestClient, email: str) -> dict[str, str]:
    password = "secure-password-long-123"
    assert client.post("/auth/register", json={
        "email": email, "display_name": email.split("@")[0], "password": password,
    }).status_code == 201
    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_tenant_impact_preview_is_organization_scoped(tmp_path):
    client = TestClient(create_app(tmp_path / "impact-tenant.sqlite3"))
    owner_a = _account(client, "impact-a@example.com")
    owner_b = _account(client, "impact-b@example.com")
    org_a = client.post("/organizations", headers=owner_a, json={"name": "Impact A"}).json()["organization_id"]
    org_b = client.post("/organizations", headers=owner_b, json={"name": "Impact B"}).json()["organization_id"]
    mission_response = client.post(
        f"/organizations/{org_a}/omniogen/missions", headers=owner_a,
        json={
            "module_id": "worldcore.ai-runtime", "purpose": "Tenant impact",
            "capabilities": ["ai.execute"],
            "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
            "max_steps": 2, "max_cost_units": 2, "max_impact_units": 2,
        },
    )
    assert mission_response.status_code == 201
    mission_id = mission_response.json()["mission_id"]

    payload = _plan(mission_id)
    denied = client.post(
        f"/organizations/{org_b}/omniogen/impact-preview", headers=owner_b, json=payload,
    )
    assert denied.status_code == 404

    allowed = client.post(
        f"/organizations/{org_a}/omniogen/impact-preview", headers=owner_a, json=payload,
    )
    assert allowed.status_code == 200
    assert allowed.json()["decision"] == "allow"

    pending = client.post(
        f"/organizations/{org_a}/omniogen/impact-preview", headers=owner_a,
        json=_plan(mission_id, external_side_effect=True),
    )
    assert pending.status_code == 200
    assert pending.json()["approval_status"] == "pending"
    approved = client.post(
        f"/organizations/{org_a}/omniogen/impact-preview/{pending.json()['preview_id']}/decision",
        headers=owner_a, json={"decision": "approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "approved"
    cross_tenant_decision = client.post(
        f"/organizations/{org_b}/omniogen/impact-preview/{pending.json()['preview_id']}/decision",
        headers=owner_b, json={"decision": "approved"},
    )
    assert cross_tenant_decision.status_code == 404

    evidence = client.get(
        f"/organizations/{org_a}/omniogen/missions/evidence", headers=owner_a,
    ).json()
    assert any(item["event_type"] == "impact.preview" for item in evidence["receipts"])
    global_evidence = client.get("/omniogen/missions/evidence").json()
    assert all(item["mission_id"] != mission_id for item in global_evidence["receipts"])



def test_approved_preview_is_bound_to_exact_task_and_consumed_once(tmp_path):
    class RemoteProvider:
        name = "remote-provider"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            return ProviderResponse(text="approved:" + prompt, provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(RemoteProvider())
    client = TestClient(create_app(tmp_path / "impact-approval-execution.sqlite3", orchestrator))
    mission = _mission(client, max_steps=2)
    preview = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], target="remote-provider:small", external_side_effect=True,
    ))
    assert preview.status_code == 200
    assert preview.json()["decision"] == "approval_required"
    assert len(preview.json()["plan_hash"]) == 64
    alternate_prompt = client.post("/omniogen/impact-preview", json=_plan(
        mission["mission_id"], target="remote-provider:small", external_side_effect=True,
        context={"task_prompt": "a different exact prompt"},
    ))
    assert alternate_prompt.status_code == 200
    assert alternate_prompt.json()["plan_hash"] != preview.json()["plan_hash"]
    preview_id = preview.json()["preview_id"]

    approved = client.post(
        f"/omniogen/impact-preview/{preview_id}/decision", json={"decision": "approved"},
    )
    assert approved.status_code == 200
    assert approved.json()["approval_status"] == "approved"

    mismatched = client.post("/tasks", json={
        "prompt": "must not run under a different prompt",
        "provider": "remote-provider", "model": "small",
        "mission_contract_id": mission["mission_id"], "impact_approval_id": preview_id,
    })
    assert mismatched.status_code == 201
    mismatch_run = client.post(f"/tasks/{mismatched.json()['task_id']}/run")
    assert mismatch_run.status_code == 403
    assert client.get(f"/omniogen/missions/{mission['mission_id']}").json()["used_steps"] == 0

    matching = client.post("/tasks", json={
        "prompt": "approved task",
        "provider": "remote-provider", "model": "small",
        "mission_contract_id": mission["mission_id"], "impact_approval_id": preview_id,
    })
    assert matching.status_code == 201
    completed = client.post(f"/tasks/{matching.json()['task_id']}/run")
    assert completed.status_code == 200
    assert completed.json()["status"] == "succeeded"

    replay = client.post("/tasks", json={
        "prompt": "approval replay must fail",
        "provider": "remote-provider", "model": "small",
        "mission_contract_id": mission["mission_id"], "impact_approval_id": preview_id,
    })
    assert replay.status_code == 201
    assert client.post(f"/tasks/{replay.json()['task_id']}/run").status_code == 403



def test_blocked_execution_preview_never_dispatches_provider(tmp_path):
    calls = []

    class LocalProvider:
        name = "ollama"

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            calls.append(prompt)
            return ProviderResponse(text="must not run", provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(LocalProvider())
    client = TestClient(create_app(tmp_path / "impact-blocked-dispatch.sqlite3", orchestrator))
    mission = _mission(client, forbidden_actions=["ai.task.execute"])
    task = client.post("/tasks", json={
        "prompt": "forbidden task", "provider": "ollama", "model": "small",
        "mission_contract_id": mission["mission_id"],
    })
    assert task.status_code == 201
    denied = client.post(f"/tasks/{task.json()['task_id']}/run")
    assert denied.status_code == 403
    assert calls == []
    assert client.get(f"/omniogen/missions/{mission['mission_id']}").json()["used_steps"] == 0
