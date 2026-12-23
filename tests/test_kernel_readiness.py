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
    evidence = {
        name: {
            "status": "verified",
            "evidence_ref": f"review://{name}",
            "verified_by": "independent-reviewer",
            "verified_at": "2026-12-23T00:00:00Z",
        }
        for name in REQUIRED_PRODUCTION_GATES
    }
    report = evaluate_production_readiness(
        evidence,
        evidence_verifier=lambda gate, record: (
            record["evidence_ref"] == f"review://{gate}"
            and record["verified_by"] == "independent-reviewer"
        ),
    )

    assert report["status"] == "ready"
    assert report["ready"] is True
    assert report["blockers"] == []


def test_configured_or_claimed_but_unverified_controls_do_not_pass():
    evidence = {
        name: {
            "status": "verified",
            "evidence_ref": f"review://{name}",
            "verified_by": "independent-reviewer",
            "verified_at": "2026-12-23T00:00:00Z",
        }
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


def test_verified_label_without_traceable_evidence_is_not_accepted():
    evidence = {
        name: {
            "status": "verified",
            "evidence_ref": f"review://{name}",
            "verified_by": "reviewer",
            "verified_at": "2026-12-23T00:00:00Z",
        }
        for name in REQUIRED_PRODUCTION_GATES
    }
    evidence["host_os_sandbox"] = {"status": "verified"}

    report = evaluate_production_readiness(evidence)

    assert report["ready"] is False
    assert report["blockers"] == ["host_os_sandbox"]
    assert (
        report["gates"]["host_os_sandbox"]["reason"]
        == "missing_traceable_evidence"
    )


def test_evidence_without_trusted_verifier_fails_closed():
    evidence = {
        name: {
            "status": "verified",
            "evidence_ref": f"review://{name}",
            "verified_by": "independent-reviewer",
            "verified_at": "2026-12-23T00:00:00Z",
        }
        for name in REQUIRED_PRODUCTION_GATES
    }

    report = evaluate_production_readiness(evidence)

    assert report["ready"] is False
    assert report["blockers"] == list(REQUIRED_PRODUCTION_GATES)
    assert all(
        item["reason"] == "trusted_verifier_unavailable"
        for item in report["gates"].values()
    )


def test_trusted_verifier_exception_fails_closed():
    evidence = {
        name: {
            "status": "verified",
            "evidence_ref": f"review://{name}",
            "verified_by": "independent-reviewer",
            "verified_at": "2026-12-23T00:00:00Z",
        }
        for name in REQUIRED_PRODUCTION_GATES
    }

    def broken_verifier(_gate, _record):
        raise RuntimeError("verification service unavailable")

    report = evaluate_production_readiness(
        evidence,
        evidence_verifier=broken_verifier,
    )

    assert report["ready"] is False
    assert report["blockers"] == list(REQUIRED_PRODUCTION_GATES)


def test_truthy_non_boolean_verifier_result_is_rejected():
    evidence = {
        name: {
            "status": "verified",
            "evidence_ref": f"review://{name}",
            "verified_by": "independent-reviewer",
            "verified_at": "2026-12-23T00:00:00Z",
        }
        for name in REQUIRED_PRODUCTION_GATES
    }

    report = evaluate_production_readiness(
        evidence,
        evidence_verifier=lambda _gate, _record: "true",
    )

    assert report["ready"] is False
    assert report["blockers"] == list(REQUIRED_PRODUCTION_GATES)
    assert all(
        item["reason"] == "trusted_verifier_rejected"
        for item in report["gates"].values()
    )
