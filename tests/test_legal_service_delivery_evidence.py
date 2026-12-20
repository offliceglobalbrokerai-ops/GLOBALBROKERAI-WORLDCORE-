import sqlite3
from datetime import datetime, timezone

import pytest

from worldcore.legal_service_delivery_evidence import (
    LegalServiceDeliveryEvidenceEngine,
    ServiceEvidenceError,
    ServiceEvent,
    ServiceRecord,
)

NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)
HASH = "e" * 64


def service(service_id="service-1"):
    return ServiceRecord(
        service_id, "CZ", "case-2026-1", "decision-document",
        HASH, "recipient-reference-1", "data_box", "district-court",
        "delivery-proof", HASH, "delivery proof excerpt", "reviewer", NOW,
    )


def event(event_id="event-1", event_type="made_available"):
    return ServiceEvent(
        event_id, "service-1", event_type, NOW, NOW,
        "data-box-message-123", "delivery-event-proof", HASH,
        "message availability excerpt", "reviewer", NOW,
        {"system_status": "available"},
    )


def test_add_service_and_read_empty_timeline():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    result = engine.get_timeline("service-1")
    assert result["service"]["delivery_channel"] == "data_box"
    assert result["events"] == []


def test_identical_service_import_is_idempotent():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    engine.add_service(service())
    assert engine.coverage_status()["service_records"] == 1


def test_conflicting_service_id_rejected():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    item = service()
    changed = ServiceRecord(
        item.service_id, item.jurisdiction_id, item.proceeding_id,
        item.document_ref, item.document_sha256, item.recipient_ref,
        "postal_registered", item.originating_authority, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by,
        item.reviewed_at,
    )
    with pytest.raises(ServiceEvidenceError):
        engine.add_service(changed)


def test_unknown_delivery_channel_rejected():
    engine = LegalServiceDeliveryEvidenceEngine()
    item = service()
    bad = ServiceRecord(
        item.service_id, item.jurisdiction_id, item.proceeding_id,
        item.document_ref, item.document_sha256, item.recipient_ref,
        "telepathy", item.originating_authority, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by,
        item.reviewed_at,
    )
    with pytest.raises(ServiceEvidenceError):
        engine.add_service(bad)


def test_bad_document_hash_rejected():
    engine = LegalServiceDeliveryEvidenceEngine()
    item = service()
    bad = ServiceRecord(
        item.service_id, item.jurisdiction_id, item.proceeding_id,
        item.document_ref, "bad", item.recipient_ref, item.delivery_channel,
        item.originating_authority, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(ServiceEvidenceError):
        engine.add_service(bad)


def test_event_requires_existing_service():
    engine = LegalServiceDeliveryEvidenceEngine()
    with pytest.raises(ServiceEvidenceError):
        engine.add_event(event())


def test_add_events_and_order_timeline():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    engine.add_event(event("opened", "opened"))
    engine.add_event(event("available", "made_available"))
    result = engine.get_timeline("service-1")
    assert [item["event_type"] for item in result["events"]] == [
        "made_available", "opened"
    ]


def test_duplicate_event_id_conflict_rejected():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    engine.add_event(event())
    item = event()
    bad = ServiceEvent(
        item.event_id, item.service_id, item.event_type, item.occurred_at,
        item.recorded_at, item.channel_reference, item.source_ref,
        item.source_sha256, "different excerpt", item.reviewed_by,
        item.reviewed_at, item.metadata,
    )
    with pytest.raises(ServiceEvidenceError):
        engine.add_event(bad)


def test_unknown_event_type_rejected():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    item = event()
    bad = ServiceEvent(
        item.event_id, item.service_id, "automatic_legal_fiction",
        item.occurred_at, item.recorded_at, item.channel_reference,
        item.source_ref, item.source_sha256, item.source_excerpt,
        item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(ServiceEvidenceError):
        engine.add_event(bad)


def test_naive_timestamp_rejected():
    engine = LegalServiceDeliveryEvidenceEngine()
    item = service()
    bad = ServiceRecord(
        item.service_id, item.jurisdiction_id, item.proceeding_id,
        item.document_ref, item.document_sha256, item.recipient_ref,
        item.delivery_channel, item.originating_authority, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by,
        datetime(2026, 12, 20),
    )
    with pytest.raises(ServiceEvidenceError):
        engine.add_service(bad)


def test_event_source_digest_verification():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    source = b"delivery-event-proof bytes"
    import hashlib
    digest = hashlib.sha256(source).hexdigest()
    item = event()
    valid = ServiceEvent(
        item.event_id, item.service_id, item.event_type, item.occurred_at,
        item.recorded_at, item.channel_reference, item.source_ref, digest,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    engine.add_event(valid)
    assert engine.verify_event_source_digest(item.event_id, source)


def test_coverage_never_claims_legal_effectiveness():
    status = LegalServiceDeliveryEvidenceEngine().coverage_status()
    assert status["delivery_effectiveness_verified"] is False
    assert status["deadline_triggers_verified"] is False


def test_service_record_is_append_only():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with engine._connect() as db:
            db.execute(
                "UPDATE legal_service_records SET recipient_ref = ? WHERE service_id = ?",
                ("changed-recipient", "service-1"),
            )


def test_delivery_events_are_append_only():
    engine = LegalServiceDeliveryEvidenceEngine()
    engine.add_service(service())
    engine.add_event(event())
    with pytest.raises(Exception, match="append-only"):
        with engine._connect() as db:
            db.execute(
                "DELETE FROM legal_service_events WHERE event_id = ?",
                ("event-1",),
            )
