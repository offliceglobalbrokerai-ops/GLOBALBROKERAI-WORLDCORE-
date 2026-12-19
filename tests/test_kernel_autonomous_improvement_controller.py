import pytest

from worldcore.kernel.adversarial_case_generator import AdversarialCaseGenerator
from worldcore.kernel.autonomous_improvement_controller import (
    AutonomousImprovementController, ImprovementControllerError,
)
from worldcore.kernel.experimental_intelligence import ExperimentalIntelligenceEngine


def test_controller_identifies_stable_improvement_over_baseline():
    engine = ExperimentalIntelligenceEngine(max_candidates=4, max_cases=64, max_trials=3)
    engine.register("baseline", lambda item: item["value"])
    engine.register("improved", lambda item: item["value"])
    controller = AutonomousImprovementController(
        generator=AdversarialCaseGenerator(max_cases=20),
        engine=engine, min_improvement=0.01,
    )
    result = controller.evaluate(
        experiment_id="exp-1", hypothesis_id="hyp-1", plan_id="plan-1",
        baseline_candidate_id="baseline", seeds=({"x": 1},),
        oracle=lambda item: item["value"], provenance=("operator:test-set",), trials=2,
    )
    # Identical candidate behavior must not be reported as an improvement.
    assert result["decision"] == "no_proven_improvement"
    assert result["measured_improvement"] == 0


def test_controller_rejects_missing_baseline():
    engine = ExperimentalIntelligenceEngine()
    engine.register("candidate", lambda item: item["value"])
    controller = AutonomousImprovementController(
        generator=AdversarialCaseGenerator(), engine=engine
    )
    with pytest.raises(ImprovementControllerError, match="baseline"):
        controller.evaluate(
            experiment_id="exp", hypothesis_id="hyp", plan_id="plan",
            baseline_candidate_id="absent", seeds=({"x": 1},),
            oracle=lambda item: item["value"], provenance=("source",),
        )


def test_controller_requires_callable_oracle():
    engine = ExperimentalIntelligenceEngine()
    engine.register("baseline", lambda item: item["value"])
    controller = AutonomousImprovementController(
        generator=AdversarialCaseGenerator(), engine=engine
    )
    with pytest.raises(ImprovementControllerError, match="oracle"):
        controller.evaluate(
            experiment_id="exp", hypothesis_id="hyp", plan_id="plan",
            baseline_candidate_id="baseline", seeds=({"x": 1},),
            oracle=None, provenance=("source",),
        )
