"""Supervisory meta-core for AI CORE ONE and its bounded agent services.

The meta-core observes and coordinates existing components; it does not create
physical compute, execute generated source, or silently change trust policy.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from worldcore.ai.compute_accelerator import AdaptiveComputeAccelerator
from worldcore.ai.core_one import AICoreOne
from worldcore.ai.evolution_coordinator import EvolutionCoordinator
from worldcore.ai.resource_governor import (
    DeviceResourceGovernor,
    ResourceBudget,
    ResourceSample,
)
from worldcore.ai.result_verifier import (
    AgentReview,
    VerificationReport,
)


class CandidateVerificationBlocked(RuntimeError):
    """Candidate failed the mandatory independent-review gate."""


@dataclass(frozen=True)
class VerifiedCandidate:
    result_json: str
    result_digest: str
    verification: VerificationReport

    @property
    def result(self) -> Any:
        """Return a fresh data copy so callers cannot mutate the verified snapshot."""
        return json.loads(self.result_json)


@dataclass(frozen=True)
class MetaCoreStatus:
    state: str
    core_closed: bool
    pending_tasks: int
    running_tasks: int
    runtime_worker_limit: int
    configured_worker_limit: int
    virtual_node_count: int
    verification_required: bool
    physical_compute_created: bool
    reasons: tuple[str, ...]


class AIMetaCore:
    """Top-level supervisor for CORE ONE, agent coordination and resource policy."""

    def __init__(
        self,
        *,
        core: AICoreOne,
        coordinator: EvolutionCoordinator,
        resource_governor: DeviceResourceGovernor,
        accelerator: AdaptiveComputeAccelerator,
        verification_required: bool = True,
    ) -> None:
        if not isinstance(core, AICoreOne):
            raise TypeError("core must be an AICoreOne instance")
        if not isinstance(coordinator, EvolutionCoordinator):
            raise TypeError("coordinator must be an EvolutionCoordinator instance")
        if coordinator.core is not core:
            raise ValueError("coordinator must supervise the supplied CORE ONE instance")
        if not isinstance(resource_governor, DeviceResourceGovernor):
            raise TypeError("resource_governor must be a DeviceResourceGovernor instance")
        if not isinstance(accelerator, AdaptiveComputeAccelerator):
            raise TypeError("accelerator must be an AdaptiveComputeAccelerator instance")
        if not isinstance(verification_required, bool):
            raise TypeError("verification_required must be a boolean")
        self.core = core
        self.coordinator = coordinator
        self.resource_governor = resource_governor
        self.accelerator = accelerator
        self.verification_required = verification_required

    def apply_resource_budget(
        self, sample: ResourceSample | None = None
    ) -> ResourceBudget:
        """Apply conservative admission limits; in-flight tasks are not terminated."""
        return self.resource_governor.apply(self.core, sample)

    def verify_candidate(
        self,
        *,
        producer_id: str,
        result: Any,
        reviews: tuple[AgentReview, ...] | list[AgentReview],
        required_reviewers: int = 2,
    ) -> VerificationReport:
        """Run the coordinator's independent review gate for a candidate result."""
        return self.coordinator.verify_candidate_result(
            producer_id=producer_id,
            result=result,
            reviews=reviews,
            required_reviewers=required_reviewers,
        )

    def accept_candidate(
        self,
        *,
        producer_id: str,
        result: Any,
        reviews: tuple[AgentReview, ...] | list[AgentReview],
        required_reviewers: int = 2,
    ) -> VerifiedCandidate:
        """Return a candidate only after mandatory independent verification."""
        if not self.verification_required:
            raise CandidateVerificationBlocked(
                "candidate acceptance is disabled while verification policy is off"
            )
        result_json = json.dumps(
            result, ensure_ascii=False, sort_keys=True,
            separators=(",", ":"), allow_nan=False,
        )
        snapshot = json.loads(result_json)
        report = self.verify_candidate(
            producer_id=producer_id,
            result=snapshot,
            reviews=reviews,
            required_reviewers=required_reviewers,
        )
        if not report.verified:
            raise CandidateVerificationBlocked(
                f"candidate blocked by verification status: {report.status}"
            )
        return VerifiedCandidate(
            result_json=result_json,
            result_digest=report.result_digest,
            verification=report,
        )

    def status(self) -> MetaCoreStatus:
        """Return a read-only, deterministic supervisory health snapshot."""
        snapshot = self.core.snapshot()
        reasons: list[str] = []
        if snapshot["closed"]:
            state = "offline"
            reasons.append("core_closed")
        else:
            state = "operational"
        pending = int(snapshot["pending_tasks"])
        running = int(snapshot["running_tasks"])
        if pending >= int(snapshot["max_pending"]):
            state = "degraded" if state != "offline" else state
            reasons.append("global_queue_at_capacity")
        if int(snapshot["runtime_worker_limit"]) < int(snapshot["max_workers"]):
            state = "degraded" if state != "offline" else state
            reasons.append("resource_governor_reduced_worker_admission")
        if not self.verification_required:
            reasons.append("candidate_verification_policy_disabled")
        return MetaCoreStatus(
            state=state,
            core_closed=bool(snapshot["closed"]),
            pending_tasks=pending,
            running_tasks=running,
            runtime_worker_limit=int(snapshot["runtime_worker_limit"]),
            configured_worker_limit=int(snapshot["max_workers"]),
            virtual_node_count=int(snapshot["virtual_node_count"]),
            verification_required=self.verification_required,
            physical_compute_created=False,
            reasons=tuple(reasons),
        )

    def diagnostics(self) -> dict[str, Any]:
        """Collect component snapshots without exposing credentials or task payloads."""
        status = self.status()
        return {
            "meta_core": {
                "verification_required": self.verification_required,
                "physical_compute_created": False,
                "generated_code_execution": False,
                "automatic_source_control_mutation": False,
            },
            "status": {
                "state": status.state,
                "reasons": list(status.reasons),
            },
            "core_one": self.core.snapshot(),
            "resource_governor": self.resource_governor.snapshot(),
            "compute_accelerator": self.accelerator.snapshot(),
        }
