"""Production readiness must never be inferred from control-plane health."""

from worldcore.kernel.readiness import (
    REQUIRED_PRODUCTION_GATES,
    evaluate_production_readiness,
)


def test_missing_security_evidence_never_reports_production_ready():
    report = evaluate_production_readiness()

    assert report["status"] == "not_ready"
    assert report["ready"] is False
    assert report["blockers"] == list(REQUIRED_PRODUCTION_GATES)
    assert all(
        item["status"] == "unverified"
        for item in report["gates"].values()
    )


def test_every_required_gate_needs_explicit_verified_evidence():
    evidence = {name: {"status": "verified"} for name in REQUIRED_PRODUCTION_GATES}
    report = evaluate_production_readiness(evidence)

    assert report["status"] == "ready"
    assert report["ready"] is True
    assert report["blockers"] == []


def test_configured_or_claimed_but_unverified_controls_do_not_pass():
    evidence = {
        name: {"status": "verified"}
        for name in REQUIRED_PRODUCTION_GATES
    }
    evidence["host_os_sandbox"] = {"status": "configured"}
    evidence["seccomp_enforcement"] = {"status": True}

    report = evaluate_production_readiness(evidence)

    assert report["ready"] is False
    assert set(report["blockers"]) == {
        "host_os_sandbox",
        "seccomp_enforcement",
    }
