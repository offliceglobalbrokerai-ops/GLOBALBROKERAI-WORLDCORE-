from fastapi.testclient import TestClient

from worldcore.ai.subfunction_catalogue import default_catalogue
from worldcore.ai.subfunction_registry import SubfunctionRegistry
from worldcore.app import create_app


def test_default_catalogue_has_exactly_one_thousand_unique_ids():
    items = default_catalogue()
    ids = [item.subfunction_id for item in items]
    assert len(items) == 1000
    assert len(set(ids)) == 1000
    assert ids[0] == "ORC-0001"
    assert ids[-1] == "ORC-1000"
    assert len({item.area_id for item in items}) == 10


def test_default_catalogue_is_planned_not_claimed_implemented(tmp_path):
    registry = SubfunctionRegistry(tmp_path / "catalogue.db")
    registry.register_catalogue(default_catalogue())
    summary = registry.summary()
    assert summary["total"] == 1000
    assert summary["areas"] == 10
    assert summary["by_status"] == {"planned": 1000}


def test_application_startup_seeds_catalogue_idempotently(tmp_path):
    database = tmp_path / "worldcore.db"
    first = TestClient(create_app(database_path=database))
    second = TestClient(create_app(database_path=database))
    assert first.get("/ai/orchestrator/subfunctions/summary").json()["total"] == 1000
    assert second.get("/ai/orchestrator/subfunctions/summary").json()["total"] == 1000


def test_catalogue_api_paginates_and_filters_by_area(tmp_path):
    client = TestClient(create_app(database_path=tmp_path / "api.db"))
    page = client.get("/ai/orchestrator/subfunctions?area_id=ORC-01&limit=1000")
    assert page.status_code == 200
    payload = page.json()
    assert len(payload["items"]) == 100
    assert all(item["area_id"] == "ORC-01" for item in payload["items"])
    assert payload["items"][0]["subfunction_id"] == "ORC-0001"
    assert payload["items"][-1]["subfunction_id"] == "ORC-0100"


def test_orchestrator_refuses_unverified_subfunctions_until_evidence_exists(tmp_path):
    from worldcore.ai.orchestrator import AIOrchestrator, SubfunctionNotReady

    registry = SubfunctionRegistry(tmp_path / "orchestrator.db")
    registry.register_catalogue(default_catalogue())
    orchestrator = AIOrchestrator()
    orchestrator.attach_subfunction_registry(registry)
    try:
        orchestrator.require_verified_subfunction("ORC-0001")
    except SubfunctionNotReady:
        pass
    else:
        raise AssertionError("planned subfunction must not be executable")

    registry.set_status(
        "ORC-0001", "verified", actor_id="reviewer",
        implementation_ref="worldcore/ai/example_handler.py",
        test_ref="tests/test_ai_example_handler.py",
    )
    verified = orchestrator.require_verified_subfunction("ORC-0001")
    assert verified["status"] == "verified"
    assert verified["implementation_ref"] == "worldcore/ai/example_handler.py"


def test_status_api_requires_configured_admin_token_and_evidence(tmp_path, monkeypatch):
    monkeypatch.setenv("WORLDCORE_API_TOKEN", "test-admin-secret")
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(database_path=tmp_path / "admin.db"))
    url = "/ai/orchestrator/subfunctions/ORC-0001/status"
    denied = client.post(url, json={"status": "implemented"})
    assert denied.status_code == 401
    invalid = client.post(
        url, headers={"Authorization": "Bearer test-admin-secret"},
        json={"status": "implemented"},
    )
    assert invalid.status_code == 422
    accepted = client.post(
        url, headers={"Authorization": "Bearer test-admin-secret"},
        json={
            "status": "verified",
            "implementation_ref": "worldcore/ai/handler.py",
            "test_ref": "tests/test_handler.py",
        },
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "verified"
    assert accepted.json()["updated_by"] == "configured-api-admin"
