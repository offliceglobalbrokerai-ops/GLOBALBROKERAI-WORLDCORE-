"""Evidence-backed proposals from verified evolution knowledge."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from worldcore.ai.evolution_coordinator import EvolutionCoordinator, EvolutionPlan
from worldcore.ai.evolution_knowledge_engine import EvolutionKnowledgeEngine, EvolutionKnowledgeRecord


@dataclass(frozen=True)
class EvolutionExperimentProposal:
    proposal_id: str
    owner_id: str
    source_record_id: str
    source_evidence_fingerprint: str
    component: str
    hypothesis: str
    target_metric: str
    direction: str
    rationale: str
    requires_human_review: bool = True


class EvolutionExperimentGenerator:
    """Draft provenance-preserving proposals; never schedules or executes work."""

    def __init__(self, knowledge: EvolutionKnowledgeEngine) -> None:
        if not isinstance(knowledge, EvolutionKnowledgeEngine):
            raise TypeError("knowledge must be an EvolutionKnowledgeEngine instance")
        self.knowledge = knowledge

    @staticmethod
    def _from_record(record: EvolutionKnowledgeRecord):
        if record.experiment_status != "verified_for_human_review":
            return ()
        analysis = record.evidence.get("analysis")
        if not isinstance(analysis, dict) or analysis.get("evidence_complete") is not True:
            return ()
        if analysis.get("status") != "verified_for_human_review":
            return ()
        insights = analysis.get("insights")
        hypotheses = analysis.get("follow_up_hypotheses")
        if not isinstance(insights, list) or not isinstance(hypotheses, list):
            return ()
        if any(isinstance(i, dict) and i.get("severity") == "error" for i in insights):
            return ()
        proposals = []
        for index, item in enumerate(hypotheses):
            if not isinstance(item, dict):
                continue
            statement, metric = item.get("statement"), item.get("target_metric")
            direction, rationale = item.get("direction"), item.get("rationale")
            if not all(isinstance(v, str) and v.strip() for v in
                       (statement, metric, direction, rationale)):
                continue
            if direction not in {"higher", "lower"} or len(statement) > 2000:
                continue
            if len(metric) > 80 or len(rationale) > 2000:
                continue
            proposals.append(EvolutionExperimentProposal(
                f"{record.record_id}:{index}", record.owner_id, record.record_id,
                record.evidence_fingerprint, record.component, statement, metric,
                direction, rationale,
            ))
        return tuple(proposals)

    def propose_from_record(self, record_id: str, *, owner_id: str):
        record = self.knowledge.get(record_id, owner_id=owner_id)
        if record is None:
            raise KeyError("knowledge record not found")
        return self._from_record(record)

    def propose_recent(self, *, owner_id: str, limit: int = 20):
        result = []
        for record in self.knowledge.list_recent(owner_id=owner_id, limit=limit):
            result.extend(self._from_record(record))
        return tuple(result)

    def create_plan(
        self, proposal: EvolutionExperimentProposal, coordinator: EvolutionCoordinator,
        *, owner_id: str, baseline_commit: str, candidate_ref: str,
        context: Mapping[str, Any] | None = None,
    ) -> EvolutionPlan:
        if not isinstance(proposal, EvolutionExperimentProposal):
            raise TypeError("proposal must be an EvolutionExperimentProposal")
        if not isinstance(coordinator, EvolutionCoordinator):
            raise TypeError("coordinator must be an EvolutionCoordinator")
        if owner_id != proposal.owner_id:
            raise PermissionError("proposal owner mismatch")
        if not isinstance(baseline_commit, str) or not baseline_commit.strip():
            raise ValueError("baseline_commit must be non-empty")
        if not isinstance(candidate_ref, str) or not candidate_ref.strip():
            raise ValueError("candidate_ref must be non-empty")
        plan_context = dict(context or {})
        if "evolution_provenance" in plan_context:
            raise ValueError("context cannot override evolution provenance")
        plan_context["evolution_provenance"] = {
            "proposal_id": proposal.proposal_id,
            "source_record_id": proposal.source_record_id,
            "source_evidence_fingerprint": proposal.source_evidence_fingerprint,
            "requires_human_review": True,
        }
        return coordinator.create_plan(
            owner_id=owner_id, component=proposal.component,
            hypothesis=proposal.hypothesis, baseline_commit=baseline_commit,
            candidate_ref=candidate_ref, target_metric=proposal.target_metric,
            direction=proposal.direction, context=plan_context,
        )
