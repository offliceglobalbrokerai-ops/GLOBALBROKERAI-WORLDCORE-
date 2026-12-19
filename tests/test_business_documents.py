from __future__ import annotations

import sqlite3

import pytest

from worldcore.business_documents import BusinessDocumentStore


def _document(store: BusinessDocumentStore, tenant: str = "tenant-a"):
    return store.create_document(
        tenant_id=tenant, actor_id="member-1", title="Master agreement",
        category="legal", description="Approved supplier agreement",
        file_name="agreement.pdf", media_type="application/pdf", size_bytes=1024,
        sha256="a" * 64, storage_key=f"blob-{tenant}-v1", change_note="Initial upload",
    )


def _contract(store: BusinessDocumentStore, document: dict):
    return store.create_contract(
        tenant_id="tenant-a", actor_id="member-1", contract_number="CTR-001",
        title="Supplier agreement", counterparty_ref="supplier-1",
        document_id=document["document_id"], currency_code="EUR", value_minor=125000,
        starts_on="2027-01-01", ends_on="2027-12-31",
    )


def test_document_versions_are_tenant_scoped_immutable_and_optimistic():
    store = BusinessDocumentStore(":memory:")
    doc = _document(store)
    assert store.list_documents(tenant_id="tenant-b") == []
    assert store.list_document_versions(
        tenant_id="tenant-b", document_id=doc["document_id"]
    ) == []
    updated = store.add_document_version(
        tenant_id="tenant-a", actor_id="member-1", document_id=doc["document_id"],
        expected_version=1, file_name="agreement-v2.pdf", media_type="application/pdf",
        size_bytes=2048, sha256="b" * 64, storage_key="blob-tenant-a-v2",
        change_note="Revised terms",
    )
    assert updated["latest_version"] == 2
    assert updated["version"] == 2
    with pytest.raises(ValueError):
        store.add_document_version(
            tenant_id="tenant-a", actor_id="member-1", document_id=doc["document_id"],
            expected_version=1, file_name="stale.pdf", media_type="application/pdf",
            size_bytes=100, sha256="c" * 64, storage_key="blob-stale",
        )
    with store._connect() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE business_document_versions SET file_name='tampered' WHERE document_id=?",
                       (doc["document_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM business_document_versions WHERE document_id=?",
                       (doc["document_id"],))


def test_document_workflow_requires_review_and_uses_separate_state_version():
    store = BusinessDocumentStore(":memory:")
    doc = _document(store)
    review = store.transition_document(
        tenant_id="tenant-a", actor_id="member-1", document_id=doc["document_id"],
        expected_version=1, status="review",
    )
    assert (review["status"], review["version"], review["latest_version"]) == ("review", 2, 1)
    with pytest.raises(ValueError):
        store.transition_document(
            tenant_id="tenant-a", actor_id="member-1", document_id=doc["document_id"],
            expected_version=2, status="approved",
        )
    approved = store.transition_document(
        tenant_id="tenant-a", actor_id="member-1", document_id=doc["document_id"],
        expected_version=2, status="approved", approval_reference="review-approval-1",
    )
    assert (approved["status"], approved["version"]) == ("approved", 3)
    with pytest.raises(ValueError):
        store.transition_document(
            tenant_id="tenant-a", actor_id="member-1", document_id=doc["document_id"],
            expected_version=2, status="archived",
        )


def test_document_metadata_rejects_paths_invalid_hashes_and_duplicate_storage_keys():
    store = BusinessDocumentStore(":memory:")
    with pytest.raises(ValueError):
        store.create_document(
            tenant_id="tenant-a", actor_id="member-1", title="Bad path",
            category="legal", file_name="../secret.pdf", media_type="application/pdf",
            size_bytes=20, sha256="a" * 64, storage_key="object-1",
        )
    with pytest.raises(ValueError):
        store.create_document(
            tenant_id="tenant-a", actor_id="member-1", title="Bad hash",
            category="legal", file_name="file.pdf", media_type="application/pdf",
            size_bytes=20, sha256="invalid", storage_key="object-2",
        )
    _document(store)
    with pytest.raises(sqlite3.IntegrityError):
        store.create_document(
            tenant_id="tenant-a", actor_id="member-1", title="Duplicate key",
            category="legal", file_name="copy.pdf", media_type="application/pdf",
            size_bytes=20, sha256="d" * 64, storage_key="blob-tenant-a-v1",
        )


def test_contract_lifecycle_requires_approval_and_signature_evidence():
    store = BusinessDocumentStore(":memory:")
    doc = _document(store)
    contract = _contract(store, doc)
    with pytest.raises(ValueError):
        store.transition_contract(
            tenant_id="tenant-a", actor_id="member-1", contract_id=contract["contract_id"],
            expected_version=1, status="approved",
        )
    review = store.transition_contract(
        tenant_id="tenant-a", actor_id="member-1", contract_id=contract["contract_id"],
        expected_version=1, status="review",
    )
    approved = store.transition_contract(
        tenant_id="tenant-a", actor_id="member-1", contract_id=contract["contract_id"],
        expected_version=review["version"], status="approved",
        approval_reference="approval-record-100",
    )
    with pytest.raises(ValueError):
        store.transition_contract(
            tenant_id="tenant-a", actor_id="member-1", contract_id=contract["contract_id"],
            expected_version=approved["version"], status="active",
        )
    active = store.transition_contract(
        tenant_id="tenant-a", actor_id="member-1", contract_id=contract["contract_id"],
        expected_version=approved["version"], status="active",
        signature_evidence_reference="external-signature-envelope-100",
    )
    assert active["status"] == "active"
    assert active["signature_evidence_reference"] == "external-signature-envelope-100"


def test_contract_and_document_links_cannot_cross_tenant_boundaries():
    store = BusinessDocumentStore(":memory:")
    doc = _document(store, "tenant-a")
    with pytest.raises(ValueError):
        store.create_contract(
            tenant_id="tenant-b", actor_id="member-b", contract_number="CTR-X",
            title="Cross tenant", counterparty_ref="party-x", document_id=doc["document_id"],
        )
    contract = _contract(store, doc)
    assert store.list_contracts(tenant_id="tenant-b") == []
    assert store.list_contracts(tenant_id="tenant-a")[0]["contract_id"] == contract["contract_id"]


def test_obligations_require_evidence_for_fulfilment_and_enforce_versions():
    store = BusinessDocumentStore(":memory:")
    doc = _document(store)
    contract = _contract(store, doc)
    obligation = store.create_obligation(
        tenant_id="tenant-a", actor_id="member-1", contract_id=contract["contract_id"],
        title="Deliver annual compliance report", due_date="2027-06-30",
        responsible_ref="supplier-1",
    )
    with pytest.raises(ValueError):
        store.update_obligation(
            tenant_id="tenant-a", actor_id="member-1", obligation_id=obligation["obligation_id"],
            expected_version=1, status="fulfilled",
        )
    started = store.update_obligation(
        tenant_id="tenant-a", actor_id="member-1", obligation_id=obligation["obligation_id"],
        expected_version=1, status="in_progress",
    )
    fulfilled = store.update_obligation(
        tenant_id="tenant-a", actor_id="member-1", obligation_id=obligation["obligation_id"],
        expected_version=started["version"], status="fulfilled",
        evidence_reference="evidence-document-88",
    )
    assert fulfilled["status"] == "fulfilled"
    assert store.list_obligations(
        tenant_id="tenant-a", contract_id=contract["contract_id"], status="fulfilled"
    )


def test_document_contract_audit_is_append_only():
    store = BusinessDocumentStore(":memory:")
    doc = _document(store)
    events = store.audit_history(
        tenant_id="tenant-a", entity_type="document", entity_id=doc["document_id"],
    )
    assert events
    with store._connect() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE business_document_audit SET action='tampered' WHERE event_id=?",
                       (events[0]["event_id"],))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM business_document_audit WHERE event_id=?",
                       (events[0]["event_id"],))
