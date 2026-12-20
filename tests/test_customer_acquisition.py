from __future__ import annotations

import sqlite3

import pytest

from worldcore.crm import CustomerRelationshipStore
from worldcore.customer_acquisition import CustomerAcquisitionStore


def _stores(path):
    crm = CustomerRelationshipStore(path)
    acq = CustomerAcquisitionStore(path)
    lead = crm.create_entity(
        tenant_id="org-a", actor_id="user-a", entity_type="lead",
        display_name="Example Prospect", email="prospect@example.test",
        source="website",
    )
    return crm, acq, lead


def test_campaign_lifecycle_and_tenant_isolation(tmp_path):
    _, store, _ = _stores(tmp_path / "worldcore.db")
    campaign = store.create_campaign(
        tenant_id="org-a", actor_id="user-a", name="Spring campaign",
        channel="website", budget_minor=25000, currency_code="EUR",
    )
    assert campaign["status"] == "draft"
    scheduled = store.transition_campaign(
        tenant_id="org-a", actor_id="user-a", campaign_id=campaign["campaign_id"],
        expected_version=1, status="scheduled",
    )
    assert scheduled["version"] == 2
    assert store.list_campaigns(tenant_id="org-b") == []
    with pytest.raises(ValueError, match="version conflict"):
        store.transition_campaign(
            tenant_id="org-a", actor_id="user-a", campaign_id=campaign["campaign_id"],
            expected_version=1, status="active",
        )
    with pytest.raises(ValueError, match="Invalid campaign state"):
        store.transition_campaign(
            tenant_id="org-a", actor_id="user-a", campaign_id=campaign["campaign_id"],
            expected_version=2, status="completed",
        )


def test_attribution_requires_tenant_owned_lead_source_and_campaign(tmp_path):
    _, store, lead = _stores(tmp_path / "worldcore.db")
    source = store.create_source(
        tenant_id="org-a", actor_id="user-a", source_type="website", name="Main website",
    )
    campaign = store.create_campaign(
        tenant_id="org-a", actor_id="user-a", name="Website launch",
    )
    attribution = store.add_attribution(
        tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
        source_id=source["source_id"], campaign_id=campaign["campaign_id"],
    )
    assert attribution["lead_entity_id"] == lead["entity_id"]
    with pytest.raises(ValueError, match="Lead not found"):
        store.add_attribution(
            tenant_id="org-b", actor_id="user-b", lead_entity_id=lead["entity_id"],
            source_id=source["source_id"],
        )
    with pytest.raises(ValueError, match="Source not found"):
        store.add_attribution(
            tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
            source_id="missing",
        )


def test_activity_and_followup_are_tenant_scoped_and_versioned(tmp_path):
    _, store, lead = _stores(tmp_path / "worldcore.db")
    activity = store.add_activity(
        tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
        activity_type="call", subject="Discovery call", body="Needs a proposal.",
        occurred_at="2026-12-20T10:00:00Z",
    )
    assert activity["activity_type"] == "call"
    assert len(store.list_activities(tenant_id="org-a", lead_entity_id=lead["entity_id"])) == 1
    with pytest.raises(ValueError, match="Lead not found"):
        store.add_activity(
            tenant_id="org-b", actor_id="user-b", lead_entity_id=lead["entity_id"],
            activity_type="note", subject="Cross-tenant attempt",
        )
    task = store.create_followup(
        tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
        assigned_to="user-a", due_at="2026-12-21T09:00:00Z",
        task_text="Send approved proposal", priority=1,
    )
    done = store.update_followup(
        tenant_id="org-a", actor_id="user-a", followup_id=task["followup_id"],
        expected_version=1, status="done",
    )
    assert done["version"] == 2
    with pytest.raises(ValueError, match="version conflict"):
        store.update_followup(
            tenant_id="org-a", actor_id="user-a", followup_id=task["followup_id"],
            expected_version=1, status="open",
        )
    assert store.update_followup(
        tenant_id="org-b", actor_id="user-b", followup_id=task["followup_id"],
        expected_version=2, status="open",
    ) is None


def test_integration_event_is_idempotent(tmp_path):
    _, store, _ = _stores(tmp_path / "worldcore.db")
    args = dict(
        tenant_id="org-a", provider="mail-provider",
        provider_event_id="evt-001", event_type="message.received",
        payload_hash="a" * 64,
    )
    first = store.record_integration_event(**args)
    second = store.record_integration_event(**args)
    assert first["duplicate"] is False
    assert second["duplicate"] is True
    assert first["event_id"] == second["event_id"]


def test_acquisition_audit_is_append_only(tmp_path):
    _, store, _ = _stores(tmp_path / "worldcore.db")
    campaign = store.create_campaign(
        tenant_id="org-a", actor_id="user-a", name="Audit campaign",
    )
    assert store.audit_history(
        tenant_id="org-a", entity_type="campaign", entity_id=campaign["campaign_id"],
    )
    with sqlite3.connect(tmp_path / "worldcore.db") as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE acq_audit SET action='tampered' WHERE entity_id=?",
                       (campaign["campaign_id"],))



def test_followup_queue_filters_by_status_and_assignee(tmp_path):
    _, store, lead = _stores(tmp_path / "worldcore.db")
    own = store.create_followup(
        tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
        assigned_to="user-a", due_at="2026-12-21T09:00:00Z", task_text="Call prospect",
    )
    store.create_followup(
        tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
        assigned_to="user-b", due_at="2026-12-22T09:00:00Z", task_text="Prepare proposal",
    )
    store.update_followup(
        tenant_id="org-a", actor_id="user-a", followup_id=own["followup_id"],
        expected_version=1, status="done",
    )
    assert len(store.list_followups(tenant_id="org-a", status="open")) == 1
    assert len(store.list_followups(tenant_id="org-a", assigned_to="user-a")) == 1
    assert store.list_followups(tenant_id="org-b") == []



def test_followup_terminal_state_cannot_be_reopened(tmp_path):
    _, store, lead = _stores(tmp_path / "worldcore.db")
    task = store.create_followup(
        tenant_id="org-a", actor_id="user-a", lead_entity_id=lead["entity_id"],
        assigned_to="user-a", due_at="2026-12-22T09:00:00Z", task_text="Close the loop",
    )
    store.update_followup(
        tenant_id="org-a", actor_id="user-a", followup_id=task["followup_id"],
        expected_version=1, status="done",
    )
    with pytest.raises(ValueError, match="Invalid follow-up state transition"):
        store.update_followup(
            tenant_id="org-a", actor_id="user-a", followup_id=task["followup_id"],
            expected_version=2, status="open",
        )
