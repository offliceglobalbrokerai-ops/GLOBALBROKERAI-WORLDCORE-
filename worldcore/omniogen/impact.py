"""Deterministic, side-effect-free pre-action impact assessment for OMNIOGEN."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field


class ImpactPlan(BaseModel):
    mission_id: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=1, max_length=200)
    target: str = Field(min_length=1, max_length=500)
    capability: str = Field(min_length=1, max_length=128)
    estimated_steps: int = Field(default=1, ge=1, le=1000)
    estimated_cost_units: int = Field(default=0, ge=0, le=1_000_000)
    estimated_impact_units: int = Field(default=0, ge=0, le=1_000_000)
    reversibility: Literal["reversible", "partially_reversible", "irreversible"] = "reversible"
    external_side_effect: bool = False
    data_sensitivity: Literal["public", "internal", "confidential", "restricted"] = "internal"
    context: dict[str, Any] = Field(default_factory=dict, max_length=30)


class ImpactPreview:
    """Pure policy evaluation. It never dispatches actions or consumes mission budgets."""

    HIGH_IMPACT = 50
    CRITICAL_ACTIONS = {"financial_transfer", "credential_export", "security_disable", "mass_delete"}
    ACTION_CAPABILITIES = {
        "ai.task.execute": "ai.execute",
        "files.read": "files.read",
        "files.write": "files.write",
        "calendar.read": "calendar.read",
        "calendar.write": "calendar.write",
        "email.read": "email.read",
        "email.send": "email.send",
        "plugin.invoke": "plugin.invoke",
    }

    @staticmethod
    def assess(plan: ImpactPlan, mission: dict[str, Any] | None) -> dict[str, Any]:
        reasons: list[str] = []
        mitigations: list[str] = []
        risk_points = 0
        if mission is None:
            reasons.append("mission_not_found_or_out_of_scope")
        else:
            if mission.get("status") != "active":
                reasons.append("mission_not_active")
            try:
                expiry = datetime.fromisoformat(str(mission["expires_at"]))
                if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
                    reasons.append("mission_expired")
            except (KeyError, ValueError, TypeError):
                reasons.append("mission_expiry_invalid")
            if plan.capability not in mission.get("capabilities", []):
                reasons.append("capability_not_in_mission")
            required_capability = ImpactPreview.ACTION_CAPABILITIES.get(plan.action)
            if required_capability is None:
                reasons.append("action_not_supported_by_generic_preview")
            elif required_capability != plan.capability:
                reasons.append("action_capability_mismatch")
            if plan.action in mission.get("forbidden_actions", []):
                reasons.append("action_explicitly_forbidden")
            if mission.get("used_steps", 0) + plan.estimated_steps > mission.get("max_steps", 0):
                reasons.append("step_budget_exceeded")
            if mission.get("used_cost_units", 0) + plan.estimated_cost_units > mission.get("max_cost_units", 0):
                reasons.append("cost_budget_exceeded")
            if mission.get("used_impact_units", 0) + plan.estimated_impact_units > mission.get("max_impact_units", 0):
                reasons.append("impact_budget_exceeded")
        if plan.action in ImpactPreview.CRITICAL_ACTIONS:
            reasons.append("critical_action_requires_separate_specialized_workflow")
        if plan.reversibility == "irreversible":
            risk_points += 4
            mitigations.append("Vyžádat výslovné lidské schválení a ověřený plán obnovy.")
        elif plan.reversibility == "partially_reversible":
            risk_points += 2
            mitigations.append("Připravit a ověřit kompenzační postup.")
        if plan.external_side_effect:
            risk_points += 3
            mitigations.append("Omezit cílový systém a vyžádat schválení před externím účinkem.")
        if plan.data_sensitivity == "confidential":
            risk_points += 2
            mitigations.append("Minimalizovat přenášená data a ověřit oprávnění příjemce.")
        elif plan.data_sensitivity == "restricted":
            risk_points += 4
            mitigations.append("Vyžadovat samostatnou kontrolu přístupu a schválení správce.")
        if plan.estimated_impact_units >= ImpactPreview.HIGH_IMPACT:
            risk_points += 2
            mitigations.append("Rozdělit změnu na menší kroky a zkontrolovat rozsah dopadu.")
        if plan.estimated_cost_units >= 100:
            risk_points += 1
            mitigations.append("Ověřit nákladový limit a potvrdit odhad před spuštěním.")
        if risk_points >= 6:
            risk = "critical"
        elif risk_points >= 3:
            risk = "high"
        elif risk_points >= 1:
            risk = "medium"
        else:
            risk = "low"
        approval_required = risk in {"medium", "high", "critical"}
        if reasons:
            decision = "block"
        elif approval_required:
            decision = "approval_required"
        else:
            decision = "allow"
        if not mitigations and decision == "allow":
            mitigations.append("Bez dodatečné mitigace podle zadaných údajů; před provedením znovu ověřit kontrakt.")
        return {
            "decision": decision,
            "risk": risk,
            "risk_points": risk_points,
            "approval_required": approval_required,
            "reasons": reasons,
            "mitigations": mitigations,
            "mission_id": plan.mission_id,
            "action": plan.action,
            "target": plan.target,
            "estimated_steps": plan.estimated_steps,
            "estimated_cost_units": plan.estimated_cost_units,
            "estimated_impact_units": plan.estimated_impact_units,
            "budget_consumed": False,
            "execution_started": False,
            "model": "deterministic-rules-v1",
        }
