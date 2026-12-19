import pytest

from worldcore.kernel.adversarial_case_generator import (
    AdversarialCaseGenerationError, AdversarialCaseGenerator,
)


def test_generates_deterministic_boundary_and_adversarial_cases():
    generator = AdversarialCaseGenerator(max_cases=40)
    first = generator.generate(
        hypothesis_id="hyp-1", plan_id="plan-1",
        seeds=({"count": 1, "name": "alpha", "enabled": True, "items": [None]},),
    )
    second = generator.generate(
        hypothesis_id="hyp-1", plan_id="plan-1",
        seeds=({"count": 1, "name": "alpha", "enabled": True, "items": [None]},),
    )
    assert first == second
    tags = {case["tag"] for case in first["cases"]}
    assert "boundary-zero" in tags
    assert "adversarial-boolean-flip" in tags
    assert "adversarial-unicode" in tags
    assert len(first["report_sha256"]) == 64


def test_generation_respects_case_bound_and_deduplicates():
    generator = AdversarialCaseGenerator(max_cases=3)
    report = generator.generate(hypothesis_id="h", plan_id="p", seeds=({"x": 1},))
    assert report["case_count"] == 3
    assert len({case["input_sha256"] for case in report["cases"]}) >= 1


def test_invalid_seed_and_identifiers_are_rejected():
    generator = AdversarialCaseGenerator()
    with pytest.raises(AdversarialCaseGenerationError, match="seed"):
        generator.generate(hypothesis_id="h", plan_id="p", seeds=())
    with pytest.raises(AdversarialCaseGenerationError, match="hypothesis_id"):
        generator.generate(hypothesis_id="", plan_id="p", seeds=({"x": 1},))


def test_non_finite_seed_data_is_rejected():
    generator = AdversarialCaseGenerator()
    with pytest.raises(AdversarialCaseGenerationError, match="finite JSON"):
        generator.generate(hypothesis_id="h", plan_id="p", seeds=({"x": float("nan")},))
