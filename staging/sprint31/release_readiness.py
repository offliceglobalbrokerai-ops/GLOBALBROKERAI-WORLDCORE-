from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class EvidenceStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NOT_RUN = "not_run"


@dataclass(frozen=True, slots=True)
class ReleaseCheck:
    check_id: str
    status: EvidenceStatus
    evidence_ref: str | None = None


@dataclass(frozen=True, slots=True)
class ReleaseAssessment:
    ready: bool
    passed: tuple[str, ...]
    failed: tuple[str, ...]
    missing: tuple[str, ...]


class ReleaseReadiness:
    REQUIRED = (
        "source_inventory",
        "dependency_audit",
        "unit_tests",
        "integration_tests",
        "security_review",
        "tenant_isolation",
        "free_core_offline",
        "license_review",
        "backup_restore",
        "ubuntu_install",
        "documentation",
    )

    def assess(self, checks: tuple[ReleaseCheck, ...]) -> ReleaseAssessment:
        by_id: dict[str, ReleaseCheck] = {}
        for check in checks:
            if not check.check_id:
                raise ValueError("check_id is required")
            if check.check_id in by_id:
                raise ValueError(f"duplicate check: {check.check_id}")
            if check.status == EvidenceStatus.PASS and not check.evidence_ref:
                raise ValueError(f"passing check requires evidence: {check.check_id}")
            by_id[check.check_id] = check

        passed = tuple(sorted(
            key for key in self.REQUIRED
            if key in by_id and by_id[key].status == EvidenceStatus.PASS
        ))
        failed = tuple(sorted(
            key for key in self.REQUIRED
            if key in by_id and by_id[key].status == EvidenceStatus.FAIL
        ))
        missing = tuple(sorted(
            key for key in self.REQUIRED
            if key not in by_id or by_id[key].status == EvidenceStatus.NOT_RUN
        ))
        ready = len(passed) == len(self.REQUIRED) and not failed and not missing
        return ReleaseAssessment(ready, passed, failed, missing)
