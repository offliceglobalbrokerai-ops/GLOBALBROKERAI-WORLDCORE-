"""Tests for deterministic, explainable Self-Doctor finding prioritization."""
import pytest

from worldcore.kernel.prioritization import KernelFindingPrioritizer


def test_prioritizer_orders_findings_by_fixed_severity_and_assigns_ranks():
    prioritizer = KernelFindingPrioritizer()
    findings = [
        {"check": "z-info", "severity": "info", "title": "Optional feature"},
        {"check": "m-high", "severity": "high", "title": "Module issue"},
        {"check": "z-critical", "severity": "critical", "title": "Audit issue"},
        {"check": "a-critical", "severity": "critical", "title": "Database issue"},
        {"check": "a-medium", "severity": "medium", "title": "Unknown check"},
        {"check": "a-low", "severity": "low", "title": "Minor issue"},
    ]

    result = prioritizer.prioritize(findings)

    assert [item["check"] for item in result] == [
        "a-critical", "z-critical", "m-high", "a-medium", "a-low", "z-info",
    ]
    assert [item["priority"] for item in result] == [
        "P0", "P0", "P1", "P2", "P3", "P4",
    ]
    assert [item["priority_rank"] for item in result] == [1, 2, 3, 4, 5, 6]
    assert [item["priority_score"] for item in result] == [100, 100, 80, 60, 40, 10]
    assert all(item["priority_score_is_probability"] is False for item in result)


def test_prioritizer_does_not_mutate_input_and_is_deterministic():
    prioritizer = KernelFindingPrioritizer()
    findings = [
        {"check": "b", "severity": "high", "evidence": {"ok": False}},
        {"check": "a", "severity": "high", "evidence": {"ok": False}},
    ]
    original = [dict(item) for item in findings]

    first = prioritizer.prioritize(findings)
    second = prioritizer.prioritize(findings)

    assert findings == original
    assert first == second
    assert [item["check"] for item in first] == ["a", "b"]


@pytest.mark.parametrize("severity", [None, "", "urgent", "CRITICAL?"])
def test_unknown_severity_is_conservatively_escalated(severity):
    result = KernelFindingPrioritizer().prioritize([
        {"check": "future_check", "severity": severity, "evidence": {}},
    ])

    assert result[0]["severity"] == "high"
    assert result[0]["priority"] == "P1"
    assert result[0]["priority_score"] == 80
    assert "conservatively escalated" in result[0]["priority_reason"]


def test_priority_summary_includes_empty_bands():
    prioritizer = KernelFindingPrioritizer()
    findings = prioritizer.prioritize([
        {"check": "db", "severity": "critical", "evidence": {}},
        {"check": "info", "severity": "info", "evidence": {}},
    ])

    assert prioritizer.summarize(findings) == {
        "P0": 1, "P1": 0, "P2": 0, "P3": 0, "P4": 1,
    }


@pytest.mark.parametrize("value", [None, {}, "invalid"])
def test_prioritizer_rejects_non_list_input(value):
    with pytest.raises(TypeError, match="findings must be a list"):
        KernelFindingPrioritizer().prioritize(value)


def test_prioritizer_rejects_non_mapping_finding():
    with pytest.raises(TypeError, match="each finding must be a mapping"):
        KernelFindingPrioritizer().prioritize([None])
