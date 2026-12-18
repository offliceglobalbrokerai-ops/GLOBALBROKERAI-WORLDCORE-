from __future__ import annotations

import sqlite3
import pytest

from worldcore.crm import CustomerRelationshipStore


def test_crm_entity_deduplication_is_case_insensitive_and_tenant_scoped(tmp_path):
    store = CustomerRelationshipStore(tmp_path / "crm.db")
    first = store.create_entity(tenant_id="org-a", actor_id="u1", entity_type="customer",
                                display_name="Acme", email="Sales@Acme.example")
    with pytest.raises(ValueError, match="already exists"):
        store.create_entity(tenant_id="org-a", actor_id="u2", entity_type="lead",
                            display_name="Duplicate", email="sales@acme.example")
    other_tenant = store.create_entity(tenant_id="org-b", actor_id="u2", entity_type="lead",
                                       display_name="Separate", email="sales@acme.example")
    assert first["entity_id"] != other_tenant["entity_id"]


def test_lead_qualification_is_a_controlled_transition(tmp_path):
    store = CustomerRelationshipStore(tmp_path / "crm.db")
    lead = store.create_entity(tenant_id="org-a", actor_id="u1", entity_type="lead",
                               display_name="Prospect", email="p@example.test")
    qualified = store.qualify_lead(tenant_id="org-a", entity_id=lead["entity_id"], actor_id="u1")
    assert qualified["lifecycle_status"] == "qualified"
    with pytest.raises(ValueError, match="Only a new lead"):
        store.qualify_lead(tenant_id="org-a", entity_id=lead["entity_id"], actor_id="u1")


def test_consent_requires_evidence_and_is_tenant_scoped(tmp_path):
    store = CustomerRelationshipStore(tmp_path / "crm.db")
    entity = store.create_entity(tenant_id="org-a", actor_id="u1", entity_type="contact",
                                 display_name="Jane", email="jane@example.test")
    with pytest.raises(ValueError, match="evidence reference"):
        store.set_consent(tenant_id="org-a", entity_id=entity["entity_id"],
                          purpose="marketing", state="granted", actor_id="u1")
    consent = store.set_consent(tenant_id="org-a", entity_id=entity["entity_id"],
                                purpose="marketing", state="granted", actor_id="u1",
                                evidence_reference="consent-form-123")
    assert consent["state"] == "granted"
    assert store.get_entity(tenant_id="org-b", entity_id=entity["entity_id"]) is None


def test_crm_event_log_is_append_only(tmp_path):
    store = CustomerRelationshipStore(tmp_path / "crm.db")
    entity = store.create_entity(tenant_id="org-a", actor_id="u1", entity_type="customer",
                                 display_name="Acme")
    with sqlite3.connect(tmp_path / "crm.db") as db:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            db.execute("UPDATE crm_events SET action='tampered' WHERE entity_id=?", (entity["entity_id"],))
