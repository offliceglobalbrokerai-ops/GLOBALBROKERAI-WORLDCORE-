from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from worldcore.app import create_app
from worldcore.omniogen.impact import DependencyGraph, ImpactApprovalStore, ImpactPlan, ImpactPreview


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



def test_mission_governor_enforces_cost_and_impact_budgets(tmp_path):
    _app, client = _setup(tmp_path)
    mission_id = _create(client, max_cost_units=3, max_impact_units=2).json()["mission_id"]

    allowed = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read", "steps": 1,
        "cost_units": 2, "impact_units": 1,
    })
    assert allowed.status_code == 200
    assert allowed.json()["mission"]["used_cost_units"] == 2
    assert allowed.json()["mission"]["used_impact_units"] == 1

    cost_denied = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read", "cost_units": 2,
    })
    assert cost_denied.status_code == 403
    impact_denied = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read", "impact_units": 2,
    })
    assert impact_denied.status_code == 403

    current = client.get(f"/omniogen/missions/{mission_id}").json()
    assert current["used_steps"] == 1
    assert current["used_cost_units"] == 2
    assert current["used_impact_units"] == 1


def test_mission_contract_rejects_expired_contract(tmp_path):
    _app, client = _setup(tmp_path)
    expired = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    response = _create(client, expires_at=expired)
    assert response.status_code == 422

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

def test_ai_task_can_be_bound_to_and_enforced_by_a_mission_contract(tmp_path):
    from worldcore.ai.orchestrator import AIOrchestrator
    from worldcore.ai.providers import ProviderResponse

    class FakeProvider:
        name = "mission-local"
        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            return ProviderResponse(text="completed:" + prompt, provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FakeProvider())
    app = create_app(tmp_path / "mission-task.sqlite3", ai_orchestrator=orchestrator)
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime",
        "purpose": "Execute one bounded local AI task",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 1,
        "max_cost_units": 0,
        "max_impact_units": 0,
    })
    assert mission.status_code == 201
    task = client.post("/tasks", json={
        "prompt": "hello", "provider": "mission-local", "model": "small",
        "mission_contract_id": mission.json()["mission_id"],
    })
    assert task.status_code == 201
    completed = client.post(f"/tasks/{task.json()['task_id']}/run")
    assert completed.status_code == 200
    assert completed.json()["result"] == "completed:hello"
    assert client.get(f"/omniogen/missions/{mission.json()['mission_id']}").json()["used_steps"] == 1


def test_ai_task_bound_to_revoked_mission_is_denied(tmp_path):
    from worldcore.ai.orchestrator import AIOrchestrator

    orchestrator = AIOrchestrator()
    app = create_app(tmp_path / "mission-revoked-task.sqlite3", ai_orchestrator=orchestrator)
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime",
        "purpose": "Bounded task",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 1,
    })
    assert mission.status_code == 201
    mission_id = mission.json()["mission_id"]
    assert client.post(f"/omniogen/missions/{mission_id}/revoke").json()["revoked"] is True
    task = client.post("/tasks", json={
        "prompt": "hello", "provider": "missing", "model": "small",
        "mission_contract_id": mission_id,
    })
    assert task.status_code == 201
    assert client.post(f"/tasks/{task.json()['task_id']}/run").status_code == 403
    denied_task = client.get(f"/tasks/{task.json()['task_id']}").json()
    assert denied_task["status"] == "queued"
    assert denied_task["attempt_count"] == 0
    assert client.get(f"/tasks/{task.json()['task_id']}/attempts").json()["attempts"] == []
    evidence = client.get("/omniogen/missions/evidence").json()
    assert any(item["event_type"] == "action.denied" for item in evidence["receipts"])
    assert evidence["verification"]["valid"] is True


def test_execution_receipts_form_verifiable_hash_chain(tmp_path):
    _app, client = _setup(tmp_path)
    created = _create(client)
    mission_id = created.json()["mission_id"]
    assert client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read", "steps": 1
    }).status_code == 200
    assert client.post(f"/omniogen/missions/{mission_id}/revoke").json()["revoked"] is True

    evidence = client.get("/omniogen/missions/evidence")
    assert evidence.status_code == 200
    payload = evidence.json()
    assert payload["verification"]["valid"] is True
    assert payload["verification"]["checked"] == 3
    assert {item["event_type"] for item in payload["receipts"]} == {
        "mission.created", "action.authorized", "mission.revoked"
    }


def test_execution_receipt_verifier_detects_tampering(tmp_path):
    app, client = _setup(tmp_path)
    mission_id = _create(client).json()["mission_id"]
    store = app.state.mission_store
    with store._connect() as db:
        db.execute(
            "UPDATE omniogen_execution_receipts SET details=? WHERE mission_id=?",
            ('{"tampered":true}', mission_id),
        )
    verification = client.get("/omniogen/missions/evidence/verify")
    assert verification.status_code == 200
    assert verification.json()["valid"] is False
    assert verification.json()["reason"] == "receipt_hash_mismatch"

def test_execution_evidence_limit_does_not_limit_integrity_verification(tmp_path):
    _app, client = _setup(tmp_path)
    mission_id = _create(client).json()["mission_id"]
    assert client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "files.read", "action": "read"
    }).status_code == 200
    assert client.post(f"/omniogen/missions/{mission_id}/revoke").json()["revoked"] is True

    response = client.get("/omniogen/missions/evidence?limit=1")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["receipts"]) == 1
    assert payload["verification"]["checked"] == 3
    assert payload["verification"]["valid"] is True

def test_impact_preview_rejects_oversized_context_before_persistence(tmp_path):
    app = create_app(tmp_path / "impact-context-size.sqlite3")
    client = TestClient(app)
    response = client.post("/omniogen/impact-preview", json={
        "mission_id": "missing-mission",
        "action": "files.read",
        "target": "workspace",
        "capability": "files.read",
        "context": {"payload": "x" * 70_000},
    })
    assert response.status_code == 422
    with app.state.impact_approval_store._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM omniogen_impact_previews").fetchone()[0] == 0


def test_impact_preview_rejects_deep_and_excessive_context(tmp_path):
    app = create_app(tmp_path / "impact-context-shape.sqlite3")
    client = TestClient(app)
    deeply_nested = "leaf"
    for _ in range(14):
        deeply_nested = {"nested": deeply_nested}
    cases = [
        {"nested": deeply_nested},
        {f"key_{index}": index for index in range(31)},
    ]
    for context in cases:
        response = client.post("/omniogen/impact-preview", json={
            "mission_id": "missing-mission",
            "action": "files.read",
            "target": "workspace",
            "capability": "files.read",
            "context": context,
        })
        assert response.status_code == 422
    with app.state.impact_approval_store._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM omniogen_impact_previews").fetchone()[0] == 0

def test_impact_approval_is_tenant_scoped_and_single_use(tmp_path):
    store = ImpactApprovalStore(tmp_path / "impact-approval.sqlite3")
    plan = ImpactPlan(
        mission_id="mission-1",
        action="ai.task.execute",
        target="cloud-provider:model",
        capability="ai.execute",
        external_side_effect=True,
        context={"prompt_sha256": "a" * 64},
    )
    preview = store.save_preview(
        plan,
        {"approval_required": True, "reasons": [], "decision": "approval_required"},
        tenant_id="org-a",
        actor_id="requester",
    )
    preview_id = preview["preview_id"]

    assert store.decide(
        preview_id, "approved", tenant_id="org-b", actor_id="other-admin"
    ) is None
    approved = store.decide(
        preview_id, "approved", tenant_id="org-a", actor_id="org-admin"
    )
    assert approved["approval_status"] == "approved"
    assert approved["decided_by"] == "org-admin"

    assert store.check_approval(preview_id, plan, tenant_id="org-a") is True
    assert store.check_approval(preview_id, plan, tenant_id="org-b") is False
    changed_plan = ImpactPlan(
        mission_id="mission-1", action="ai.task.execute",
        target="different-provider:model", capability="ai.execute",
        external_side_effect=True, context={"prompt_sha256": "a" * 64},
    )
    assert store.check_approval(preview_id, changed_plan, tenant_id="org-a") is False
    assert store.consume_approval(preview_id, plan, tenant_id=None) is False
    assert store.consume_approval(preview_id, plan, tenant_id="org-a") is True
    assert store.consume_approval(preview_id, plan, tenant_id="org-a") is False
    with store._connect() as db:
        row = db.execute(
            "SELECT approval_status FROM omniogen_impact_previews WHERE preview_id=?",
            (preview_id,),
        ).fetchone()
    assert row["approval_status"] == "consumed"


def test_impact_approval_cannot_be_decided_twice(tmp_path):
    store = ImpactApprovalStore(tmp_path / "impact-decision.sqlite3")
    plan = ImpactPlan(
        mission_id="mission-2",
        action="ai.task.execute",
        target="cloud-provider:model",
        capability="ai.execute",
        external_side_effect=True,
    )
    preview = store.save_preview(
        plan,
        {"approval_required": True, "reasons": [], "decision": "approval_required"},
        tenant_id=None,
        actor_id="omniogen",
    )
    store.decide(preview["preview_id"], "approved", tenant_id=None, actor_id="admin")
    try:
        store.decide(preview["preview_id"], "rejected", tenant_id=None, actor_id="admin")
    except ValueError as exc:
        assert "not awaiting approval" in str(exc)
    else:
        raise AssertionError("A processed approval must not accept a second decision")




def test_failed_ai_task_retries_under_same_id_and_records_each_attempt(tmp_path):
    from worldcore.ai.orchestrator import AIOrchestrator
    from worldcore.ai.providers import ProviderResponse

    class FlakyProvider:
        name = "mission-local"
        def __init__(self):
            self.calls = 0

        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("temporary provider failure")
            return ProviderResponse(text="recovered:" + prompt, provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    provider = FlakyProvider()
    orchestrator.register_provider(provider)
    app = create_app(tmp_path / "mission-task-retry.sqlite3", ai_orchestrator=orchestrator)
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime",
        "purpose": "Bounded retry test",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 2,
        "max_cost_units": 0,
        "max_impact_units": 0,
    })
    assert mission.status_code == 201
    mission_id = mission.json()["mission_id"]
    created = client.post("/tasks", json={
        "prompt": "hello", "provider": "mission-local", "model": "small",
        "mission_contract_id": mission_id,
    })
    assert created.status_code == 201
    task_id = created.json()["task_id"]

    first = client.post(f"/tasks/{task_id}/run")
    assert first.status_code == 502
    assert client.get(f"/tasks/{task_id}").json()["status"] == "failed"

    retried = client.post(f"/tasks/{task_id}/retry", json={})
    assert retried.status_code == 200
    assert retried.json()["task_id"] == task_id
    assert retried.json()["status"] == "queued"
    assert retried.json()["attempt_count"] == 1

    second = client.post(f"/tasks/{task_id}/run")
    assert second.status_code == 200
    assert second.json()["task_id"] == task_id
    assert second.json()["status"] == "succeeded"
    assert second.json()["result"] == "recovered:hello"

    attempts = client.get(f"/tasks/{task_id}/attempts").json()["attempts"]
    assert [item["status"] for item in attempts] == ["failed", "succeeded"]
    assert [item["attempt_number"] for item in attempts] == [1, 2]
    current_mission = client.get(f"/omniogen/missions/{mission_id}").json()
    assert current_mission["used_steps"] == 2
    evidence = client.get("/omniogen/missions/evidence").json()
    assert any(item["event_type"] == "task.retry.requested" for item in evidence["receipts"])
    assert evidence["verification"]["valid"] is True


def test_task_retry_rejects_reuse_of_previous_impact_approval(tmp_path):
    from worldcore.ai.orchestrator import AIOrchestrator

    app = create_app(tmp_path / "task-retry-approval.sqlite3", ai_orchestrator=AIOrchestrator())
    store = app.state.task_store
    task = store.create_task(
        prompt="approved work", provider="remote", model="model",
        mission_contract_id="mission-approval", impact_approval_id="approval-once",
    )
    claimed = store.claim_task(task["task_id"])
    assert claimed is not None
    failed = store.set_task_state(task["task_id"], "failed", error="TemporaryError")
    assert failed is not None
    try:
        store.retry_failed_task(task["task_id"], impact_approval_id="approval-once")
    except ValueError as exc:
        assert "cannot be reused" in str(exc)
    else:
        raise AssertionError("A consumed approval must never be reusable for retry")
    retried = store.retry_failed_task(task["task_id"], impact_approval_id="approval-fresh")
    assert retried is not None
    assert retried["task_id"] == task["task_id"]
    assert retried["impact_approval_id"] == "approval-fresh"


def test_external_task_retry_requires_fresh_approved_preview_and_consumes_it_once(tmp_path):
    from worldcore.ai.orchestrator import AIOrchestrator
    from worldcore.ai.providers import ProviderResponse

    class FlakyRemoteProvider:
        name = "remote-retry"
        def __init__(self): self.calls = 0
        def generate(self, prompt: str, *, model: str, timeout: float = 60.0) -> ProviderResponse:
            self.calls += 1
            if self.calls == 1: raise RuntimeError("temporary remote failure")
            return ProviderResponse(text="remote-recovered:" + prompt, provider=self.name, model=model)

    orchestrator = AIOrchestrator()
    orchestrator.register_provider(FlakyRemoteProvider())
    app = create_app(tmp_path / "external-task-retry.sqlite3", ai_orchestrator=orchestrator)
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime", "purpose": "Bounded external retry",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 2, "max_cost_units": 0, "max_impact_units": 0,
    })
    assert mission.status_code == 201
    mission_id = mission.json()["mission_id"]

    def preview_and_approve():
        preview = client.post("/omniogen/impact-preview", json={
            "mission_id": mission_id, "action": "ai.task.execute",
            "target": "remote-retry:safe-model", "capability": "ai.execute",
            "estimated_steps": 1, "estimated_cost_units": 0, "estimated_impact_units": 0,
            "reversibility": "reversible", "external_side_effect": True,
            "data_sensitivity": "internal", "context": {"task_prompt": "review release"},
        })
        assert preview.status_code == 200
        preview_id = preview.json()["preview_id"]
        assert preview.json()["approval_status"] == "pending"
        decision = client.post(f"/omniogen/impact-preview/{preview_id}/decision", json={"decision": "approved"})
        assert decision.status_code == 200
        return preview_id

    initial_approval = preview_and_approve()
    created = client.post("/tasks", json={
        "prompt": "review release", "provider": "remote-retry", "model": "safe-model",
        "mission_contract_id": mission_id, "impact_approval_id": initial_approval,
    })
    assert created.status_code == 201
    task_id = created.json()["task_id"]
    assert client.post(f"/tasks/{task_id}/run").status_code == 502

    retry_preview_id = preview_and_approve()
    assert client.post(f"/tasks/{task_id}/retry", json={}).status_code == 403
    retried = client.post(f"/tasks/{task_id}/retry", json={"impact_approval_id": retry_preview_id})
    assert retried.status_code == 200
    assert retried.json()["status"] == "queued"
    completed = client.post(f"/tasks/{task_id}/run")
    assert completed.status_code == 200
    assert completed.json()["result"] == "remote-recovered:review release"

    with app.state.impact_approval_store._connect() as db:
        approval = db.execute("SELECT approval_status FROM omniogen_impact_previews WHERE preview_id=?", (retry_preview_id,)).fetchone()
    assert approval["approval_status"] == "consumed"
    attempts = client.get(f"/tasks/{task_id}/attempts").json()["attempts"]
    assert [item["status"] for item in attempts] == ["failed", "succeeded"]
    assert client.get("/omniogen/missions/evidence/verify").json()["valid"] is True


def test_impact_preview_returns_read_only_budget_snapshot_and_policy(tmp_path):
    app = create_app(tmp_path / "impact-budget-snapshot.sqlite3")
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime", "purpose": "Budget snapshot test",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 2, "max_cost_units": 5, "max_impact_units": 3,
    })
    mission_id = mission.json()["mission_id"]
    authorized = client.post(f"/omniogen/missions/{mission_id}/authorize", json={
        "capability": "ai.execute", "action": "ai.task.execute",
        "steps": 1, "cost_units": 2, "impact_units": 1,
    })
    assert authorized.status_code == 200

    response = client.post("/omniogen/impact-preview", json={
        "mission_id": mission_id, "action": "ai.task.execute",
        "target": "ollama:small", "capability": "ai.execute",
        "context": {"task_prompt": "check budget"},
        "estimated_steps": 1, "estimated_cost_units": 2,
        "estimated_impact_units": 1, "reversibility": "reversible",
        "external_side_effect": False, "data_sensitivity": "internal",
    })
    assert response.status_code == 200
    payload = response.json()
    assert payload["decision"] == "allow"
    assert payload["budget_snapshot"] == {
        "steps": {"used": 1, "maximum": 2, "remaining": 1, "requested": 1},
        "cost": {"used": 2, "maximum": 5, "remaining": 3, "requested": 2},
        "impact": {"used": 1, "maximum": 3, "remaining": 2, "requested": 1},
    }
    assert payload["approval_policy"]["medium_risk_or_higher_requires_human_approval"] is True
    assert payload["approval_policy"]["approval_window_minutes"] == 15
    assert payload["budget_consumed"] is False
    assert payload["execution_started"] is False
    current = client.get(f"/omniogen/missions/{mission_id}").json()
    assert current["used_steps"] == 1
    assert current["used_cost_units"] == 2
    assert current["used_impact_units"] == 1
    assert client.get("/omniogen/missions/evidence/verify").json()["valid"] is True


def test_impact_preview_blocks_over_budget_and_critical_actions(tmp_path):
    app = create_app(tmp_path / "impact-over-budget.sqlite3")
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime", "purpose": "Over budget test",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 2, "max_cost_units": 5, "max_impact_units": 3,
    })
    mission_id = mission.json()["mission_id"]
    over_budget = client.post("/omniogen/impact-preview", json={
        "mission_id": mission_id, "action": "ai.task.execute",
        "target": "ollama:small", "capability": "ai.execute",
        "context": {"task_prompt": "check budget"},
        "estimated_steps": 3, "estimated_cost_units": 0,
        "estimated_impact_units": 0,
    })
    assert over_budget.status_code == 200
    assert over_budget.json()["decision"] == "block"
    assert "step_budget_exceeded" in over_budget.json()["reasons"]
    assert over_budget.json()["budget_snapshot"]["steps"]["remaining"] == 2

    critical = client.post("/omniogen/impact-preview", json={
        "mission_id": mission_id, "action": "financial_transfer",
        "target": "external-account", "capability": "ai.execute",
        "estimated_steps": 1, "estimated_cost_units": 0,
        "estimated_impact_units": 0,
    })
    assert critical.status_code == 200
    assert critical.json()["decision"] == "block"
    assert "critical_action_requires_separate_specialized_workflow" in critical.json()["reasons"]
    with app.state.impact_approval_store._connect() as db:
        rows = db.execute(
            "SELECT approval_status FROM omniogen_impact_previews ORDER BY created_at"
        ).fetchall()
    assert [row["approval_status"] for row in rows] == ["not_required", "not_required"]


def test_ai_impact_preview_rejects_prompt_over_utf8_byte_limit(tmp_path):
    app = create_app(tmp_path / "impact-prompt-limit.sqlite3")
    client = TestClient(app)
    mission = client.post("/omniogen/missions", json={
        "module_id": "worldcore.ai-runtime",
        "purpose": "Bounded prompt size test",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 1,
    })
    assert mission.status_code == 201
    response = client.post("/omniogen/impact-preview", json={
        "mission_id": mission.json()["mission_id"],
        "action": "ai.task.execute",
        "target": "ollama:small",
        "capability": "ai.execute",
        "context": {"task_prompt": "ě" * 30_001},
    })
    assert response.status_code == 422
    with app.state.impact_approval_store._connect() as db:
        assert db.execute("SELECT COUNT(*) FROM omniogen_impact_previews").fetchone()[0] == 0


def test_impact_preview_records_real_request_actor_in_approval_evidence(tmp_path, monkeypatch):
    import hashlib

    monkeypatch.setenv("WORLDCORE_API_TOKEN", "impact-admin-test-token")
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    app = create_app(tmp_path / "impact-actor.sqlite3")
    client = TestClient(app)
    headers = {"Authorization": "Bearer impact-admin-test-token"}
    mission = client.post("/omniogen/missions", headers=headers, json={
        "module_id": "worldcore.ai-runtime", "purpose": "Actor attribution test",
        "capabilities": ["ai.execute"],
        "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
        "max_steps": 2,
    })
    assert mission.status_code == 201
    preview = client.post("/omniogen/impact-preview", headers=headers, json={
        "mission_id": mission.json()["mission_id"], "action": "ai.task.execute",
        "target": "ollama:small", "capability": "ai.execute",
        "external_side_effect": True, "context": {
            "task_prompt": "actor audit",
            "dependency_graph": {
                "nodes": [
                    {"id": "ollama:small", "label": "AI provider", "kind": "external", "criticality": "medium"},
                    {"id": "workspace-data", "label": "Workspace data", "kind": "data", "criticality": "critical"},
                ],
                "edges": [{"source": "ollama:small", "target": "workspace-data", "relation": "writes"}],
            },
        },
    })
    assert preview.status_code == 200
    preview_id = preview.json()["preview_id"]
    assert preview.json()["requested_by"].startswith("api-admin:")
    assert preview.json()["dependency_graph"]["status"] == "analyzed"
    assert preview.json()["dependency_graph"]["downstream"] == ["workspace-data"]
    expected_actor = "api-admin:" + hashlib.sha256(b"impact-admin-test-token").hexdigest()[:16]
    with app.state.impact_approval_store._connect() as db:
        saved = db.execute(
            "SELECT requested_by, decided_by FROM omniogen_impact_previews WHERE preview_id=?",
            (preview_id,),
        ).fetchone()
    assert saved["requested_by"] == expected_actor
    assert saved["decided_by"] is None

    decision = client.post(
        f"/omniogen/impact-preview/{preview_id}/decision",
        headers=headers, json={"decision": "approved"},
    )
    assert decision.status_code == 200
    assert decision.json()["decided_by"] == expected_actor
    with app.state.impact_approval_store._connect() as db:
        saved = db.execute(
            "SELECT requested_by, decided_by FROM omniogen_impact_previews WHERE preview_id=?",
            (preview_id,),
        ).fetchone()
    assert saved["requested_by"] == expected_actor
    assert saved["decided_by"] == expected_actor

    history = client.get("/omniogen/impact-previews?limit=10", headers=headers)
    assert history.status_code == 200
    assert [item["preview_id"] for item in history.json()["previews"]] == [preview_id]
    detail = client.get(f"/omniogen/impact-previews/{preview_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["requested_by"] == expected_actor
    assert "plan_json" not in detail.json()
    assert "task_prompt" not in str(detail.json())
    missing = client.get("/omniogen/impact-previews/not-a-real-preview", headers=headers)
    assert missing.status_code == 404
    unauthenticated = client.get("/omniogen/impact-previews")
    assert unauthenticated.status_code == 401

def test_dependency_graph_reports_transitive_blast_radius_and_critical_path():
    graph = {
        "nodes": [
            {"id": "api", "label": "API", "kind": "module", "criticality": "high"},
            {"id": "billing", "label": "Billing", "kind": "service", "criticality": "critical"},
            {"id": "ledger", "label": "Ledger", "kind": "data", "criticality": "critical"},
            {"id": "ui", "label": "User interface", "kind": "service", "criticality": "medium"},
        ],
        "edges": [
            {"source": "api", "target": "billing", "relation": "calls"},
            {"source": "billing", "target": "ledger", "relation": "writes"},
            {"source": "api", "target": "ui", "relation": "calls"},
        ],
    }
    result = DependencyGraph.analyze(graph, "api")
    assert result["status"] == "analyzed"
    assert result["changed_node"] == "api"
    assert result["downstream"] == ["billing", "ui", "ledger"]
    assert result["upstream"] == []
    assert set(result["critical_path"]) == {"api", "billing", "ledger"}


def test_dependency_graph_increases_risk_for_critical_downstream_nodes():
    graph = {
        "nodes": [
            {"id": "api", "kind": "module", "criticality": "high"},
            {"id": "billing", "kind": "service", "criticality": "critical"},
            {"id": "ledger", "kind": "data", "criticality": "critical"},
        ],
        "edges": [
            {"source": "api", "target": "billing"},
            {"source": "billing", "target": "ledger"},
        ],
    }
    plan = ImpactPlan(mission_id="m1", action="files.write", target="api", capability="files.write",
                      context={"dependency_graph": graph})
    mission = {"status": "active", "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
               "capabilities": ["files.write"], "forbidden_actions": [], "used_steps": 0, "max_steps": 10,
               "used_cost_units": 0, "max_cost_units": 10, "used_impact_units": 0, "max_impact_units": 10}
    result = ImpactPreview.assess(plan, mission)
    assert result["dependency_graph"]["status"] == "analyzed"
    assert result["risk"] == "high"
    assert result["decision"] == "approval_required"
    assert "critical_dependency_affected" in result["risk_factors"]


def test_dependency_graph_invalid_edges_fail_closed():
    graph = {"nodes": [{"id": "api"}], "edges": [{"source": "api", "target": "missing"}]}
    result = DependencyGraph.analyze(graph, "api")
    assert result["status"] == "invalid"
    plan = ImpactPlan(mission_id="m1", action="files.write", target="api", capability="files.write",
                      context={"dependency_graph": graph})
    mission = {"status": "active", "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
               "capabilities": ["files.write"], "forbidden_actions": [], "used_steps": 0, "max_steps": 10,
               "used_cost_units": 0, "max_cost_units": 10, "used_impact_units": 0, "max_impact_units": 10}
    assessed = ImpactPreview.assess(plan, mission)
    assert assessed["decision"] == "block"
    assert "dependency_graph_invalid" in assessed["reasons"]


def test_dependency_graph_target_must_match_unique_node():
    graph = {"nodes": [{"id": "a", "label": "Shared"}, {"id": "b", "label": "Shared"}], "edges": []}
    assert DependencyGraph.analyze(graph, "Shared")["status"] == "target_not_in_graph"
    assert DependencyGraph.analyze(None, "anything")["status"] == "not_provided"

def test_dependency_graph_flags_cycles_and_rejects_malformed_field_types():
    cyclic = {
        "nodes": [{"id": "a"}, {"id": "b"}],
        "edges": [{"source": "a", "target": "b"}, {"source": "b", "target": "a"}],
    }
    result = DependencyGraph.analyze(cyclic, "a")
    assert result["status"] == "analyzed"
    assert "dependency_graph_contains_cycle" in result["warnings"]
    malformed = {"nodes": [{"id": "a", "kind": []}], "edges": []}
    assert DependencyGraph.analyze(malformed, "a")["status"] == "invalid"
    malformed_edge = {"nodes": [{"id": "a"}], "edges": [{"source": [], "target": "a"}]}
    assert DependencyGraph.analyze(malformed_edge, "a")["status"] == "invalid"

def test_dependency_graph_missing_target_blocks_impact_preview():
    graph = {"nodes": [{"id": "different-target"}], "edges": []}
    plan = ImpactPlan(mission_id="m1", action="files.write", target="api", capability="files.write",
                      context={"dependency_graph": graph})
    mission = {"status": "active", "expires_at": (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
               "capabilities": ["files.write"], "forbidden_actions": [], "used_steps": 0, "max_steps": 10,
               "used_cost_units": 0, "max_cost_units": 10, "used_impact_units": 0, "max_impact_units": 10}
    result = ImpactPreview.assess(plan, mission)
    assert result["decision"] == "block"
    assert "dependency_graph_target_missing" in result["reasons"]
