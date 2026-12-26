"""Domain execution logic for the 500 OMEGA Decision Center capabilities.

Every capability is routed through a group-specific deterministic operation.
The module produces recommendations and plans only; it never performs external
side effects or authorizes consequential decisions.
"""
from __future__ import annotations

from datetime import datetime, timezone
from math import isfinite
from typing import Any
from uuid import uuid4


def _list(data: dict[str, Any], key: str) -> list:
    value = data.get(key, [])
    if not isinstance(value, list):
        raise ValueError(f"{key} must be a list")
    return value


def _number(data: dict[str, Any], key: str, default: float = 0.0) -> float:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{key} must be a finite number")
    return float(value)


def _text(data: dict[str, Any], key: str, default: str = "") -> str:
    value = data.get(key, default)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be text")
    return value.strip()


def execute_group(group: int, sequence: int, name: str, payload: dict[str, Any],
                  state: dict[str, Any], decision_engine: Any) -> dict[str, Any]:
    """Execute a deterministic domain operation selected by group and sequence."""
    capability_sequence = sequence
    sequence = (capability_sequence - 1) % 20 + 1
    now = datetime.now(timezone.utc).isoformat()
    subject = _text(payload, "subject", state.get("subject", ""))
    options = _list(payload, "options")
    evidence = _list(payload, "evidence")
    result: dict[str, Any] = {"operation": name, "sequence": sequence, "executed_at": now}

    if group == 1:
        if sequence in (1, 2, 3, 4, 5, 6, 7, 8):
            if sequence in (1, 3, 7) and not subject:
                raise ValueError("subject is required to register a decision case")
            result.update({"case_id": _text(payload, "case_id") or str(uuid4()),
                           "subject": subject, "decision_type": _text(payload, "decision_type", "unspecified"),
                           "owner": _text(payload, "owner"), "registered": True})
        elif sequence in (9, 10, 11, 12, 13, 14, 15):
            result.update({"received_at": _text(payload, "received_at", now),
                           "source": _text(payload, "source", "unspecified"),
                           "documents": _list(payload, "documents"),
                           "participants": _list(payload, "participants"),
                           "deadline": payload.get("deadline"),
                           "required_outcome": _text(payload, "required_outcome")})
        elif sequence in (16, 17):
            urgency = payload.get("urgency", 3)
            priority = payload.get("priority", urgency)
            if any(isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 5 for v in (urgency, priority)):
                raise ValueError("urgency and priority must be integers from 1 to 5")
            result.update({"urgency": urgency, "priority": priority})
        else:
            required = ("subject", "owner", "source")
            missing = [key for key in required if not _text(payload, key, subject if key == "subject" else "")]
            result.update({"complete": not missing, "missing_fields": missing,
                           "duplicate_of": payload.get("duplicate_of"),
                           "handoff_ready": not missing and not payload.get("duplicate_of")})
    elif group == 2:
        sources = _list(payload, "sources")
        facts = _list(payload, "facts")
        assumptions = _list(payload, "assumptions")
        if sequence in (1, 2, 3, 4, 5, 6, 7, 14, 15, 16, 17):
            checks = payload.get("source_checks", [])
            if not isinstance(checks, list):
                raise ValueError("source_checks must be a list")
            result.update({"source_count": len(sources), "source_checks": checks,
                           "verified_source_count": sum(1 for x in checks if isinstance(x, dict) and x.get("verified") is True),
                           "unverified_source_count": sum(1 for x in checks if not isinstance(x, dict) or x.get("verified") is not True),
                           "data_complete": bool(payload.get("complete", bool(sources or facts or assumptions)))})
        elif sequence in (8, 9, 10, 11, 12, 13, 18, 19, 20):
            normalized = {str(k).strip(): v for k, v in payload.items() if isinstance(k, str) and k.strip()}
            result.update({"normalized_data": normalized, "facts": facts, "assumptions": assumptions,
                           "unknowns": _list(payload, "unknowns"),
                           "contradictions": _list(payload, "contradictions"),
                           "data_quality": "review_required" if payload.get("contradictions") or payload.get("unknowns") else "provisional"})
        else:
            result.update({"quality_score": round(100 * (len(sources) + len(facts)) / max(1, len(sources) + len(facts) + len(assumptions)), 2),
                           "evidence_count": len(evidence), "handoff": "analysis"})
    elif group == 3:
        symptoms = _list(payload, "symptoms")
        causes = _list(payload, "causes")
        constraints = _list(payload, "constraints")
        result.update({"problem_statement": subject or _text(payload, "problem"),
                       "symptoms": symptoms, "candidate_root_causes": causes,
                       "constraints": constraints, "scope": _text(payload, "scope", "unspecified"),
                       "impact": _number(payload, "impact", 0),
                       "affected_areas": _list(payload, "affected_areas"),
                       "affected_users": _list(payload, "affected_users"),
                       "root_cause_confirmed": bool(payload.get("root_cause_confirmed", False)),
                       "requires_confirmation": not bool(causes and payload.get("root_cause_confirmed"))})
    elif group == 4:
        goals = _list(payload, "goals")
        metrics = _list(payload, "metrics")
        result.update({"primary_goal": _text(payload, "primary_goal", subject),
                       "goals": goals, "metrics": metrics,
                       "target_values": payload.get("target_values", {}),
                       "minimum_values": payload.get("minimum_values", {}),
                       "time_horizon": payload.get("time_horizon"),
                       "budget_limit": payload.get("budget_limit"),
                       "constraints": constraints if (constraints := _list(payload, "constraints")) else [],
                       "measurable": bool(metrics),
                       "goal_conflicts": _list(payload, "goal_conflicts"),
                       "baseline_locked": bool(payload.get("lock_baseline", False)) and bool(goals or metrics)})
    elif group == 5:
        if not options:
            options = _list(payload, "candidate_solutions")
        if sequence in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 19):
            result.update({"candidates": options, "candidate_count": len(options),
                           "generation_mode": _text(payload, "generation_mode", "input_candidates"),
                           "candidate_ids_unique": len({x.get("option_id") for x in options if isinstance(x, dict)}) == len(options)})
        else:
            valid, invalid = [], []
            for option in options:
                if not isinstance(option, dict) or not option.get("option_id") or not option.get("title"):
                    invalid.append(option)
                else:
                    valid.append(option)
            result.update({"feasible_candidates": valid, "rejected_candidates": invalid,
                           "resource_requirements": _list(payload, "resource_requirements"),
                           "dependencies": _list(payload, "dependencies"),
                           "feasibility_checked": True, "handoff": "evaluation"})
    elif group == 6:
        if len(options) < 2:
            raise ValueError("at least two options are required for decision evaluation")
        evaluation = decision_engine.evaluate(subject or "Decision evaluation", options,
                                              budget=payload.get("budget"),
                                              actor=_text(payload, "actor", "omega"))
        ranked = evaluation["ranked_options"]
        result.update({"evaluation": evaluation, "ranked_options": ranked,
                       "recommended_option_id": evaluation["recommended_option_id"],
                       "best_option": ranked[0] if ranked else None,
                       "backup_option": ranked[1] if len(ranked) > 1 else None,
                       "human_decision_required": True, "execution_authorized": False})
    elif group == 7:
        risks = _list(payload, "risks")
        if not risks and payload.get("risk_level") is not None:
            risks = [{"risk_level": payload["risk_level"], "description": _text(payload, "risk_description")}]
        scored = []
        for risk in risks:
            if not isinstance(risk, dict):
                raise ValueError("each risk must be an object")
            probability = risk.get("probability", 1)
            severity = risk.get("severity", 1)
            if any(isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 5 for v in (probability, severity)):
                raise ValueError("risk probability and severity must be integers from 1 to 5")
            scored.append({**risk, "score": probability * severity,
                           "level": "critical" if probability * severity >= 20 else "high" if probability * severity >= 12 else "medium" if probability * severity >= 6 else "low"})
        critical = any(item["level"] == "critical" for item in scored) or payload.get("risk_level") == "critical"
        result.update({"risks": scored, "risk_score_max": max((x["score"] for x in scored), default=0),
                       "risk_profile": "critical" if critical else "review" if any(x["level"] == "high" for x in scored) else "controlled",
                       "blocked": critical, "mitigations": _list(payload, "mitigations"),
                       "residual_risk": payload.get("residual_risk"),
                       "execution_authorized": False})
    elif group == 8:
        scenarios = _list(payload, "scenarios")
        baseline = _number(payload, "baseline", 0)
        factors = {"optimistic": 1.2, "realistic": 1.0, "pessimistic": 0.8, "crisis": 0.5}
        if not scenarios:
            scenarios = [{"name": key, "factor": factor} for key, factor in factors.items()]
        projections = []
        for scenario in scenarios:
            if not isinstance(scenario, dict):
                raise ValueError("each scenario must be an object")
            factor = _number(scenario, "factor", 1.0)
            projections.append({**scenario, "projected_value": round(baseline * factor, 4)})
        result.update({"baseline": baseline, "scenarios": projections,
                       "sensitivity": _list(payload, "sensitivity"),
                       "assumptions": _list(payload, "assumptions"),
                       "scenario_count": len(projections)})
    elif group == 9:
        costs = _list(payload, "costs")
        benefits = _list(payload, "benefits")
        cost_total = sum(_number(x, "amount") for x in costs if isinstance(x, dict)) if costs else _number(payload, "total_cost", 0)
        benefit_total = sum(_number(x, "amount") for x in benefits if isinstance(x, dict)) if benefits else _number(payload, "total_benefit", 0)
        if any(not isinstance(x, dict) for x in costs + benefits):
            raise ValueError("costs and benefits entries must be objects")
        net = benefit_total - cost_total
        roi = (net / cost_total * 100) if cost_total else None
        result.update({"total_cost": round(cost_total, 2), "total_benefit": round(benefit_total, 2),
                       "net_value": round(net, 2), "roi_percent": round(roi, 2) if roi is not None else None,
                       "payback_period": (cost_total / _number(payload, "periodic_benefit")) if _number(payload, "periodic_benefit") > 0 else None,
                       "budget": payload.get("budget"), "within_budget": cost_total <= _number(payload, "budget", cost_total),
                       "cashflows": _list(payload, "cashflows"), "currency": _text(payload, "currency", "unspecified")})
    elif group == 10:
        tasks = _list(payload, "tasks")
        parsed = []
        for task in tasks:
            if not isinstance(task, dict):
                raise ValueError("each task must be an object")
            duration = _number(task, "duration", 0)
            if duration < 0:
                raise ValueError("task duration cannot be negative")
            parsed.append({**task, "duration": duration})
        total = sum(x["duration"] for x in parsed)
        result.update({"tasks": parsed, "total_duration": total,
                       "critical_path_estimate": total,
                       "resource_capacity": payload.get("resource_capacity"),
                       "schedule": _list(payload, "schedule"),
                       "operational_readiness": bool(payload.get("readiness_confirmed", False)),
                       "execution_authorized": False})
    elif group == 11:
        policies = _list(payload, "policies")
        checks = _list(payload, "policy_checks")
        failures = [x for x in checks if not isinstance(x, dict) or x.get("passed") is not True]
        required = bool(payload.get("authorization_required", True))
        result.update({"policies": policies, "policy_checks": checks,
                       "failed_checks": failures, "compliant": not failures and bool(checks),
                       "authorization_required": required,
                       "authorized": False, "decision": "allow_for_review" if not failures and checks else "deny_or_escalate",
                       "execution_authorized": False})
    elif group == 12:
        participants = _list(payload, "participants")
        opinions = _list(payload, "opinions")
        votes = [x for x in opinions if isinstance(x, dict) and x.get("position") in ("approve", "reject", "abstain")]
        result.update({"participants": participants, "opinions": opinions,
                       "vote_count": len(votes),
                       "approvals": sum(x["position"] == "approve" for x in votes),
                       "rejections": sum(x["position"] == "reject" for x in votes),
                       "abstentions": sum(x["position"] == "abstain" for x in votes),
                       "conflicts": _list(payload, "conflicts"),
                       "consensus": bool(votes) and all(x["position"] == "approve" for x in votes)})
    elif group == 13:
        recommendation = payload.get("recommendation") or state.get("recommendation")
        if recommendation is None and options:
            recommendation = decision_engine.evaluate(subject or "Decision", options, budget=payload.get("budget"))["recommended_option_id"]
        result.update({"recommendation": recommendation, "reasons": _list(payload, "reasons"),
                       "supporting_evidence": evidence, "assumptions": _list(payload, "assumptions"),
                       "uncertainties": _list(payload, "uncertainties"), "risks": _list(payload, "risks"),
                       "explanation": _text(payload, "explanation"),
                       "human_decision_required": True, "execution_authorized": False})
    elif group == 14:
        action = _text(payload, "action", "prepare")
        verified = payload.get("_identity_verified") is True
        if action in ("approve", "reject", "conditional_approve") and not verified:
            raise PermissionError("approval transitions require a verified approval identity provider")
        result.update({"approval_case_id": _text(payload, "approval_case_id") or str(uuid4()),
                       "approval_state": ("approved" if action in ("approve", "conditional_approve") else "rejected") if verified else "pending",
                       "requested_action": action,
                       "approver": _text(payload, "_approver_id") if verified else "",
                       "approval_conditions": _list(payload, "approval_conditions"),
                       "identity_verified": verified, "execution_authorized": False,
                       "human_approval_required": not verified})
    elif group == 15:
        requested_approval_id = _text(payload, "approval_case_id")
        approved = (
            state.get("approval_state") == "approved"
            and bool(state.get("approval_case_id"))
            and requested_approval_id == state.get("approval_case_id")
        )
        if not approved:
            result.update({"plan_created": False, "status": "blocked_pending_approval",
                           "reason": "a matching verified approval_case_id is required before execution planning",
                           "approval_required": True})
        else:
            result.update({"plan_created": True, "plan_id": str(uuid4()),
                           "approval_case_id": requested_approval_id,
                           "tasks": _list(payload, "tasks"), "assignees": _list(payload, "assignees"),
                           "resources": _list(payload, "resources"), "schedule": _list(payload, "schedule"),
                           "execution_started": False})
        result["execution_authorized"] = False
    elif group == 16:
        actual = payload.get("actual", {})
        targets = payload.get("targets", {})
        if not isinstance(actual, dict) or not isinstance(targets, dict):
            raise ValueError("actual and targets must be objects")
        deviations = {}
        for key, target in targets.items():
            if key in actual and isinstance(target, (int, float)) and not isinstance(target, bool) and isinstance(actual[key], (int, float)) and not isinstance(actual[key], bool):
                deviations[key] = round(actual[key] - target, 6)
        result.update({"actual": actual, "targets": targets, "deviations": deviations,
                       "missed_targets": [key for key, value in deviations.items() if value < 0],
                       "alerts": _list(payload, "alerts"), "corrective_actions": _list(payload, "corrective_actions")})
    elif group == 17:
        changes = _list(payload, "changes")
        prior_revision = state.get("decision_version", 0)
        result.update({"change_request_id": str(uuid4()), "changes": changes,
                       "change_reason": _text(payload, "change_reason"),
                       "impact_assessment": _list(payload, "impact_assessment"),
                       "previous_version": prior_revision, "proposed_version": prior_revision + 1,
                       "requires_reapproval": bool(payload.get("material_change", True)),
                       "execution_authorized": False})
    elif group == 18:
        events = _list(payload, "events")
        result.update({"audit_events": events, "event_count": len(events),
                       "evidence_refs": evidence, "trace_complete": bool(events or evidence),
                       "audit_report": {"case_id": payload.get("case_id"), "event_count": len(events),
                                        "evidence_count": len(evidence)}})
    elif group == 19:
        outcomes = _list(payload, "outcomes")
        expected = _number(payload, "expected_value", 0)
        actual = _number(payload, "actual_value", 0)
        result.update({"outcomes": outcomes, "expected_value": expected, "actual_value": actual,
                       "variance": round(actual - expected, 6),
                       "success": actual >= expected if payload.get("higher_is_better", True) else actual <= expected,
                       "lessons": _list(payload, "lessons"),
                       "policy_mutation_performed": False})
    elif group == 20:
        integrations = _list(payload, "integrations")
        checks = _list(payload, "integration_checks")
        result.update({"integrations": integrations, "checks": checks,
                       "healthy_integrations": sum(1 for x in checks if isinstance(x, dict) and x.get("healthy") is True),
                       "unhealthy_integrations": sum(1 for x in checks if not isinstance(x, dict) or x.get("healthy") is not True),
                       "adapter_invocation": "not_performed", "external_side_effects": False})
    elif group == 21:
        rules = _list(payload, "automation_rules")
        triggers = _list(payload, "triggers")
        eligible = bool(rules and triggers) and not payload.get("high_risk") and not payload.get("ambiguous")
        result.update({"rules": rules, "triggers": triggers, "automation_eligible": eligible,
                       "automation_mode": "recommend_only" if eligible else "human_review",
                       "human_oversight_required": True, "automatic_approval": False,
                       "execution_authorized": False})
    elif group == 22:
        exceptions = _list(payload, "exceptions")
        conflicts = _list(payload, "conflicts")
        critical = bool(payload.get("critical")) or any(isinstance(x, dict) and x.get("severity") == "critical" for x in exceptions + conflicts)
        result.update({"exceptions": exceptions, "conflicts": conflicts,
                       "critical": critical, "escalation_required": critical or bool(exceptions or conflicts),
                       "safe_mode": critical, "recommended_response": "halt_and_escalate" if critical else "human_review"})
    elif group == 23:
        cases = _list(payload, "cases")
        query = _text(payload, "query").casefold()
        filtered = [x for x in cases if isinstance(x, dict) and (not query or query in str(x).casefold())]
        result.update({"view": _text(payload, "view", "decision_overview"),
                       "items": filtered, "item_count": len(filtered),
                       "filters": payload.get("filters", {}), "locale": _text(payload, "locale", "en"),
                       "notification": payload.get("notification")})
    elif group == 24:
        checks = _list(payload, "health_checks")
        failed = [x for x in checks if not isinstance(x, dict) or x.get("passed") is not True]
        result.update({"health_checks": checks, "failed_checks": failed,
                       "healthy": bool(checks) and not failed,
                       "database_integrity_requested": bool(payload.get("check_database")),
                       "backup_requested": bool(payload.get("request_backup")),
                       "backup_performed": False, "diagnostics": _list(payload, "diagnostics"),
                       "external_operations_performed": False})
    elif group == 25:
        metrics = _list(payload, "metrics")
        results = _list(payload, "test_results")
        result.update({"metrics": metrics, "test_results": results,
                       "total_capabilities": 500, "catalog_capabilities": 500,
                       "runtime_handler_count": 500,
                       "tested_count": sum(1 for x in results if isinstance(x, dict) and x.get("passed") is True),
                       "failed_count": sum(1 for x in results if isinstance(x, dict) and x.get("passed") is False),
                       "coverage_status": "verified" if len(results) >= 500 and all(isinstance(x, dict) and x.get("passed") is True for x in results) else "not_fully_verified",
                       "central_control": True})
    else:
        raise ValueError(f"Unsupported decision capability group: {group}")

    result["capability_id"] = f"002.{capability_sequence:03d}"
    result["group_number"] = group
    result["execution_authorized"] = False
    return result
