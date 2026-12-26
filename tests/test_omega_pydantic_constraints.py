import pytest
from pydantic import ValidationError

from worldcore.app import (
    OmegaDecisionRequest,
    OmegaTaskPrioritizeRequest,
)


def test_omega_decision_evidence_enforces_maximum_item_count():
    OmegaDecisionRequest(
        subject="test",
        decision="test",
        evidence=[{"id": index} for index in range(50)],
    )
    with pytest.raises(ValidationError):
        OmegaDecisionRequest(
            subject="test",
            decision="test",
            evidence=[{"id": index} for index in range(51)],
        )


def test_omega_task_list_enforces_minimum_and_maximum_item_counts():
    with pytest.raises(ValidationError):
        OmegaTaskPrioritizeRequest(tasks=[])

    with pytest.raises(ValidationError):
        OmegaTaskPrioritizeRequest(
            tasks=[
                {
                    "task_id": str(index),
                    "title": "test",
                    "impact": 1,
                    "urgency": 1,
                    "risk": 1,
                }
                for index in range(101)
            ]
        )
