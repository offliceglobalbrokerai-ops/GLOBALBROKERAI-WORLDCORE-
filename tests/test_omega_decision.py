"""Regression tests for the OMEGA evidence-backed decision evaluator."""
import pytest

from worldcore.omega_decision import OmegaDecisionEngine


def options():
    return [
        {"option_id": "a", "title": "Incremental rollout", "impact": 4,
         "confidence": 0.9, "reversibility": 5, "risk": 2, "cost": 100,
         "evidence_refs": ["test-report:42"]},
        {"option_id": "b", "title": "Full replacement", "impact": 5,
         "confidence": 0.7, "reversibility": 2, "risk": 5, "cost": 250,
         "evidence_refs": ["architecture-review:7"], "external_effect": True},
    ]


def test_ranks_options_transparently_without_authorizing_execution():
    result = OmegaDecisionEngine().evaluate("deployment strategy", options(), budget=200)
    assert result["recommended_option_id"] == "a"
    assert result["status"] == "recommendation_ready"
    assert result["execution_authorized"] is False
    assert result["human_decision_required"] is True
    assert result["ranked_options"][0]["score_breakdown"]["impact"] == 80
    assert result["ranked_options"][1]["budget_fit"] is False


def test_tie_requires_human_review_and_has_no_automatic_winner():
    items = options()
    items[1].update(impact=4, confidence=0.9, reversibility=5, risk=2, cost=100,
                    external_effect=False)
    result = OmegaDecisionEngine().evaluate("equal alternatives", items)
    assert result["status"] == "needs_human_review"
    assert result["recommended_option_id"] is None
    assert "score_tie" in result["reason_codes"]


def test_missing_evidence_blocks_recommendation():
    items = options()
    items[0]["evidence_refs"] = []
    result = OmegaDecisionEngine().evaluate("evidence gap", items)
    assert result["recommended_option_id"] is None
    assert "top_option_missing_evidence" in result["reason_codes"]


def test_high_risk_recommendation_requires_approval_and_never_executes():
    items = options()
    items[0].update(risk=4, reversibility=2, external_effect=True)
    result = OmegaDecisionEngine().evaluate("external change", items)
    assert result["approval_required"] is True
    assert result["execution_authorized"] is False
    assert "high_risk_or_low_reversibility" in result["reason_codes"]


@pytest.mark.parametrize("bad", [
    [], [{"option_id": "a"}],
    [{"option_id": "a", "title": "A", "impact": True, "confidence": 1,
      "reversibility": 5, "risk": 1, "evidence_refs": ["x"]},
     {"option_id": "b", "title": "B", "impact": 1, "confidence": 1,
      "reversibility": 5, "risk": 1, "evidence_refs": ["x"]}],
])
def test_rejects_invalid_alternatives(bad):
    with pytest.raises(ValueError):
        OmegaDecisionEngine().evaluate("invalid", bad)


def test_all_options_over_budget_requires_review():
    items = options()
    result = OmegaDecisionEngine().evaluate("budget choice", items, budget=10)
    assert result["recommended_option_id"] is None
    assert "all_options_over_budget" in result["reason_codes"]


def test_decision_api_persists_result_and_never_authorizes_execution(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from worldcore.app import create_app

    monkeypatch.delenv("WORLDCORE_API_TOKEN", raising=False)
    monkeypatch.delenv("WORLDCORE_READ_TOKEN", raising=False)
    client = TestClient(create_app(tmp_path / "decision-api.sqlite3"))
    response = client.post("/omega/decisions/evaluate", json={
        "subject": "identity rollout",
        "budget": 150,
        "options": [
            {"option_id": "gradual", "title": "Gradual rollout", "impact": 4,
             "confidence": 0.9, "reversibility": 5, "risk": 2, "cost": 100,
             "evidence_refs": ["test-report:1"]},
            {"option_id": "replace", "title": "Full replacement", "impact": 5,
             "confidence": 0.7, "reversibility": 2, "risk": 5, "cost": 250,
             "evidence_refs": ["review:2"], "external_effect": True},
        ],
    })
    assert response.status_code == 200
    result = response.json()
    assert result["recommended_option_id"] == "gradual"
    assert result["execution_authorized"] is False
    assert result["human_decision_required"] is True
    assert result["stored_decision_id"]
    assert client.get("/omega/context/decisions").json()["decisions"][0]["decision"] == "gradual"
