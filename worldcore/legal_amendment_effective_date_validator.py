"""Cross-check amendment effective dates against recorded target version timelines.

This validator flags metadata inconsistencies for human review. It does not decide
whether an amendment legally took effect or whether a version is legally correct.
"""
from __future__ import annotations

from datetime import date
from typing import Any


class LegalAmendmentEffectiveDateValidator:
    """Audit recorded amendment dates against temporal version metadata."""

    def __init__(self, temporal_engine: Any) -> None:
        self.engine = temporal_engine

    @staticmethod
    def _date(value: str, field: str) -> date:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be YYYY-MM-DD")
        try:
            parsed = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(f"{field} must be YYYY-MM-DD") from exc
        if parsed.isoformat() != value:
            raise ValueError(f"{field} must be canonical YYYY-MM-DD")
        return parsed

    def audit(self, jurisdiction_id: str, amended_act_id: str) -> dict[str, Any]:
        if not isinstance(jurisdiction_id, str) or not jurisdiction_id.strip():
            raise ValueError("jurisdiction_id is required")
        if not isinstance(amended_act_id, str) or not amended_act_id.strip():
            raise ValueError("amended_act_id is required")

        relations = self.engine.list_amendments(jurisdiction_id, amended_act_id)
        findings: list[dict[str, Any]] = []
        checked = []
        for relation in relations:
            published = self._date(relation["published_on"], "published_on")
            effective = self._date(relation["effective_from"], "effective_from")
            scope = relation["target_scope_id"]
            versions = self.engine.list_versions(
                jurisdiction_id, amended_act_id, scope
            )
            starts = {item["effective_from"] for item in versions}
            target_version = None
            if relation["target_version_id"]:
                target_version = self.engine.get_version(
                    jurisdiction_id, amended_act_id,
                    relation["target_version_id"], scope
                )

            relation_findings = []
            if effective < published:
                relation_findings.append({
                    "code": "EFFECTIVE_BEFORE_PUBLICATION",
                    "severity": "review",
                    "message": "Recorded effective date precedes recorded publication date.",
                })
            if effective.isoformat() not in starts:
                relation_findings.append({
                    "code": "NO_VERSION_STARTS_ON_AMENDMENT_DATE",
                    "severity": "review",
                    "message": "No recorded target-scope version starts on the amendment effective date.",
                })
            if relation["target_version_id"] and target_version is None:
                relation_findings.append({
                    "code": "TARGET_VERSION_NOT_FOUND",
                    "severity": "review",
                    "message": "The relation references a target version absent from the temporal register.",
                })
            if target_version and target_version["effective_from"] != effective.isoformat():
                relation_findings.append({
                    "code": "TARGET_VERSION_DATE_MISMATCH",
                    "severity": "review",
                    "message": "Referenced target version starts on a different date.",
                })

            findings.extend({
                **item,
                "relation_id": relation["relation_id"],
                "amending_act_id": relation["amending_act_id"],
                "amended_act_id": relation["amended_act_id"],
                "effective_from": relation["effective_from"],
            } for item in relation_findings)
            checked.append({
                "relation_id": relation["relation_id"],
                "amending_act_id": relation["amending_act_id"],
                "effective_from": relation["effective_from"],
                "published_on": relation["published_on"],
                "target_scope_id": scope,
                "target_version_id": relation["target_version_id"],
                "finding_count": len(relation_findings),
            })

        return {
            "jurisdiction_id": jurisdiction_id,
            "amended_act_id": amended_act_id,
            "relations_checked": len(checked),
            "finding_count": len(findings),
            "status": "review_required" if findings else "no_metadata_conflicts_detected",
            "relations": checked,
            "findings": findings,
            "legal_effect_verified": False,
            "source_authenticity_verified": False,
            "temporal_completeness_verified": False,
            "human_legal_review_required": bool(findings),
        }
