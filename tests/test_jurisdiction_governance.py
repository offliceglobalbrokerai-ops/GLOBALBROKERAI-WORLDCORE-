import sqlite3
import pytest
from worldcore.jurisdiction_rules import JurisdictionRule
from worldcore.jurisdiction_governance import JurisdictionRuleGovernance


def proposed_rule(**kwargs):
    values = dict(country_code="CZ", jurisdiction_code="COUNTRY", rule_type="privacy",
                  rule_id="privacy-policy", version=1)
    values.update(kwargs)
    return JurisdictionRule(**values)


def test_two_distinct_reviewers_are_required(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    proposal = workflow.propose(proposed_rule(), proposer="author")
    first = workflow.approve(proposal["proposal_id"], approver="reviewer-a")
    assert first["status"] == "pending" and first["approval_count"] == 1
    second = workflow.approve(proposal["proposal_id"], approver="reviewer-b")
    assert second["status"] == "approved" and second["approval_count"] == 2


def test_proposer_cannot_approve(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    proposal = workflow.propose(proposed_rule(), proposer="author")
    with pytest.raises(ValueError):
        workflow.approve(proposal["proposal_id"], approver="author")


def test_same_reviewer_cannot_approve_twice(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    proposal = workflow.propose(proposed_rule(), proposer="author")
    workflow.approve(proposal["proposal_id"], approver="reviewer-a")
    with pytest.raises(sqlite3.IntegrityError):
        workflow.approve(proposal["proposal_id"], approver="reviewer-a")


def test_rejection_closes_proposal(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    proposal = workflow.propose(proposed_rule(), proposer="author")
    rejected = workflow.approve(proposal["proposal_id"], approver="reviewer-a",
                                decision="reject", comment="Evidence insufficient")
    assert rejected["status"] == "rejected"
    with pytest.raises(ValueError):
        workflow.approve(proposal["proposal_id"], approver="reviewer-b")


def test_proposal_validation_uses_rule_schema(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    with pytest.raises(ValueError):
        workflow.propose(proposed_rule(rule_type="made_up"), proposer="author")


def test_proposal_and_approval_history_is_readable(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    proposal = workflow.propose(proposed_rule(), proposer="author")
    workflow.approve(proposal["proposal_id"], approver="reviewer-a", comment="Checked source")
    record = workflow.get(proposal["proposal_id"])
    assert record["approvals"][0]["approver"] == "reviewer-a"
    assert record["rule_hash"] and len(record["rule_hash"]) == 64


def test_status_counts(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    workflow.propose(proposed_rule(), proposer="author")
    assert workflow.status() == {"pending": 1, "approved": 0, "rejected": 0, "pending_audit_events": 1}



def test_proposal_and_review_queue_audit_events_durably(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    proposal = workflow.propose(proposed_rule(), proposer="author")
    workflow.approve(proposal["proposal_id"], approver="reviewer-a")
    events = workflow.pending_audit_events()
    assert [event["event_type"] for event in events] == [
        "jurisdiction_rule.proposed", "jurisdiction_rule.review_decided"
    ]
    assert events[0]["payload"]["rule_hash"] == proposal["rule_hash"]


def test_audit_dispatch_marks_events_only_after_recorder_succeeds(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    workflow.propose(proposed_rule(), proposer="author")

    def fail(_event_type, _payload):
        raise RuntimeError("audit journal unavailable")

    with pytest.raises(RuntimeError, match="audit journal unavailable"):
        workflow.dispatch_audit_events(fail)
    assert len(workflow.pending_audit_events()) == 1

    recorded = []
    result = workflow.dispatch_audit_events(
        lambda event_type, payload: recorded.append((event_type, payload))
    )
    assert result == {"delivered": 1, "remaining": 0}
    assert recorded[0][1]["audit_event_id"]
    assert workflow.pending_audit_events() == []


def test_audit_outbox_limit_is_validated(tmp_path):
    workflow = JurisdictionRuleGovernance(tmp_path / "governance.db")
    with pytest.raises(ValueError):
        workflow.pending_audit_events(0)
