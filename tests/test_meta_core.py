import pytest
from worldcore.ai.compute_accelerator import AdaptiveComputeAccelerator
from worldcore.ai.core_one import AICoreOne
from worldcore.ai.evolution_coordinator import EvolutionCoordinator, ROLE_DESCRIPTIONS
from worldcore.ai.evolution_ledger import EvolutionLedger
from worldcore.ai.meta_core import AIMetaCore, CandidateVerificationBlocked
from worldcore.ai.resource_governor import DeviceResourceGovernor, ResourceSample
from worldcore.ai.result_verifier import AgentReview, canonical_result_digest


def build_meta_core(tmp_path):
    core = AICoreOne(max_workers=3, max_pending=12)
    ledger = EvolutionLedger(tmp_path / "meta-core.db")
    handlers = {role: (lambda payload: {"role": payload["role"]}) for role in ROLE_DESCRIPTIONS}
    coordinator = EvolutionCoordinator(
        core, ledger, handlers=handlers, max_workers=2, max_pending=10
    )
    meta = AIMetaCore(
        core=core,
        coordinator=coordinator,
        resource_governor=DeviceResourceGovernor(
            base_max_workers=3, reserve_memory_bytes=0, bytes_per_worker=1
        ),
        accelerator=AdaptiveComputeAccelerator(),
    )
    return core, meta


def test_meta_core_reports_operational_read_only_status(tmp_path):
    core, meta = build_meta_core(tmp_path)
    try:
        status = meta.status()
        assert status.state == "operational"
        assert status.core_closed is False
        assert status.physical_compute_created is False
        assert status.verification_required is True
    finally:
        core.shutdown()


def test_meta_core_applies_resource_budget_to_core_one(tmp_path):
    core, meta = build_meta_core(tmp_path)
    try:
        budget = meta.apply_resource_budget(
            ResourceSample(
                cpu_count=2,
                memory_total_bytes=8_000_000_000,
                memory_available_bytes=8_000_000_000,
                cpu_load_percent=10,
            )
        )
        assert budget.max_workers == 1
        assert core.snapshot()["runtime_worker_limit"] == 1
        assert meta.status().state == "degraded"
    finally:
        core.shutdown()


def test_meta_core_verification_gate_rejects_insufficient_reviews(tmp_path):
    core, meta = build_meta_core(tmp_path)
    try:
        result = {"candidate": "change"}
        digest = canonical_result_digest(result)
        report = meta.verify_candidate(
            producer_id="agent-a",
            result=result,
            reviews=[AgentReview("agent-b", digest, "approve", "reviewed")],
        )
        assert report.status == "insufficient_reviews"
        assert not report.verified
    finally:
        core.shutdown()


def test_meta_core_diagnostics_disclose_safety_boundaries(tmp_path):
    core, meta = build_meta_core(tmp_path)
    try:
        diagnostics = meta.diagnostics()
        assert diagnostics["meta_core"]["generated_code_execution"] is False
        assert diagnostics["meta_core"]["automatic_source_control_mutation"] is False
        assert diagnostics["core_one"]["physical_compute_created"] is False
    finally:
        core.shutdown()



def test_meta_core_accepts_only_verified_candidate(tmp_path):
    core, meta = build_meta_core(tmp_path)
    try:
        candidate = {"candidate": "safe change"}
        digest = canonical_result_digest(candidate)
        with pytest.raises(CandidateVerificationBlocked, match="candidate blocked"):
            meta.accept_candidate(
                producer_id="agent-a",
                result=candidate,
                reviews=[AgentReview("reviewer-a", digest, "approve", "checked")],
            )
        accepted = meta.accept_candidate(
            producer_id="agent-a",
            result=candidate,
            reviews=[
                AgentReview("reviewer-a", digest, "approve", "checked"),
                AgentReview("reviewer-b", digest, "approve", "reproduced"),
            ],
        )
        assert accepted.result == candidate
        assert accepted.result_digest == digest
        assert accepted.verification.verified
        exposed = accepted.result
        exposed["candidate"] = "mutated by caller"
        assert accepted.result["candidate"] == "safe change"
    finally:
        core.shutdown()


def test_meta_core_fails_closed_when_verification_policy_is_disabled(tmp_path):
    core = AICoreOne(max_workers=2, max_pending=4)
    ledger = EvolutionLedger(tmp_path / "meta-core-disabled.db")
    handlers = {role: (lambda payload: payload) for role in ROLE_DESCRIPTIONS}
    coordinator = EvolutionCoordinator(
        core, ledger, handlers=handlers, max_workers=1, max_pending=2
    )
    meta = AIMetaCore(
        core=core,
        coordinator=coordinator,
        resource_governor=DeviceResourceGovernor(
            base_max_workers=2, reserve_memory_bytes=0, bytes_per_worker=1
        ),
        accelerator=AdaptiveComputeAccelerator(),
        verification_required=False,
    )
    try:
        with pytest.raises(Exception, match="verification policy is off"):
            meta.accept_candidate(
                producer_id="agent-a", result={"ok": True}, reviews=[]
            )
    finally:
        core.shutdown()
