import pytest

from staging.sprint31.release_readiness import (
    EvidenceStatus,
    ReleaseCheck,
    ReleaseReadiness,
)


def test_release_is_blocked_when_evidence_is_missing():
    result = ReleaseReadiness().assess(())
    assert result.ready is False
    assert "ubuntu_install" in result.missing
    assert "unit_tests" in result.missing


def test_release_requires_evidence_reference_for_pass():
    with pytest.raises(ValueError, match="requires evidence"):
        ReleaseReadiness().assess((
            ReleaseCheck("source_inventory", EvidenceStatus.PASS),
        ))


def test_release_rejects_duplicate_check_ids():
    with pytest.raises(ValueError, match="duplicate check"):
        ReleaseReadiness().assess((
            ReleaseCheck("unit_tests", EvidenceStatus.PASS, "artifact://one"),
            ReleaseCheck("unit_tests", EvidenceStatus.PASS, "artifact://two"),
        ))


def test_release_requires_every_required_check_to_pass():
    checks = tuple(
        ReleaseCheck(key, EvidenceStatus.PASS, f"evidence://{key}")
        for key in ReleaseReadiness.REQUIRED
    )
    result = ReleaseReadiness().assess(checks)
    assert result.ready is True
    assert len(result.passed) == len(ReleaseReadiness.REQUIRED)


def test_failed_check_blocks_release():
    checks = tuple(
        ReleaseCheck(
            key,
            EvidenceStatus.FAIL if key == "ubuntu_install" else EvidenceStatus.PASS,
            None if key == "ubuntu_install" else f"evidence://{key}",
        )
        for key in ReleaseReadiness.REQUIRED
    )
    result = ReleaseReadiness().assess(checks)
    assert result.ready is False
    assert result.failed == ("ubuntu_install",)
