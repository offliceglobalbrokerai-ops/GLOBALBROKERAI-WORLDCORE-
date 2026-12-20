import sqlite3
from datetime import date, datetime, timezone

import pytest

from worldcore.legal_service_delivery_evidence import (
    LegalServiceDeliveryEvidenceEngine,
    ServiceEvent,
    ServiceRecord,
)
from worldcore.legal_service_effect_and_deadline_trigger import (
    LegalServiceEffectAndDeadlineTriggerEngine,
    ServiceEffectAssessment,
    ServiceEffectError,
    ServiceEffectRule,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
HASH = "f" * 64


def make_engine():
    evidence = LegalServiceDeliveryEvidenceEngine()
    evidence.add_service(ServiceRecord(
        "service-1", "CZ", "case-1", "decision-1", HASH, "recipient-1",
        "data_box", "court-1", "service-proof", HASH, "service excerpt",
        "reviewer", NOW,
    ))
    evidence.add_event(ServiceEvent(
        "event-1", "service-1", "made_available", NOW, NOW,
        "message-1", "event-proof", HASH, "availability excerpt",
        "reviewer", NOW,
    ))
    return LegalServiceEffectAndDeadlineTriggerEngine(evidence)


def rule(rule_id="cz-data-box-civil"):
    return ServiceEffectRule(
        rule_id, "CZ", "data_box", "civil", ("made_available", "delivered"),
        "act-99", "section-17", "version-2026", date(2026, 1, 1), None,
        "official-source", HASH, "legal service rule excerpt", "reviewer", NOW,
        {"review_required_for_exceptions": True},
    )


def assessment(
    assessment_id="assessment-1",
    status="effective",
    effective_at=NOW,
    trigger_at=NOW,
):
    return ServiceEffectAssessment(
        assessment_id, "cz-data-box-civil", "service-1", "event-1",
        status, effective_at, trigger_at, "Reviewed against cited version",
        None, "decision-source", HASH, "reviewed legal assessment excerpt",
        "reviewer", NOW,
    )


def test_add_rule_and_find_by_date():
    engine = make_engine()
    engine.add_rule(rule())
    result = engine.find_rules("CZ", "data_box", "civil", "2026-06-01")
    assert len(result) == 1
    assert result[0]["legal_effect_automatically_determined"] is False


def test_identical_rule_import_is_idempotent():
    engine = make_engine()
    engine.add_rule(rule())
    engine.add_rule(rule())
    assert engine.coverage_status()["rule_records"] == 1


def test_conflicting_rule_duplicate_rejected():
    engine = make_engine()
    engine.add_rule(rule())
    item = rule()
    changed = ServiceEffectRule(
        item.rule_id, item.jurisdiction_id, item.delivery_channel,
        item.proceeding_type, ("opened",), item.act_id, item.provision_id,
        item.version_id, item.valid_from, item.valid_until, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by,
        item.reviewed_at, item.conditions,
    )
    with pytest.raises(ServiceEffectError):
        engine.add_rule(changed)


def test_empty_qualifying_events_rejected():
    engine = make_engine()
    item = rule()
    bad = ServiceEffectRule(
        item.rule_id, item.jurisdiction_id, item.delivery_channel,
        item.proceeding_type, (), item.act_id, item.provision_id, item.version_id,
        item.valid_from, item.valid_until, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(ServiceEffectError):
        engine.add_rule(bad)


def test_assessment_requires_existing_rule():
    engine = make_engine()
    with pytest.raises(ServiceEffectError):
        engine.add_assessment(assessment())


def test_effective_assessment_requires_effective_timestamp():
    engine = make_engine()
    engine.add_rule(rule())
    with pytest.raises(ServiceEffectError):
        engine.add_assessment(assessment(effective_at=None))


def test_non_effective_assessment_cannot_set_trigger():
    engine = make_engine()
    engine.add_rule(rule())
    with pytest.raises(ServiceEffectError):
        engine.add_assessment(assessment(status="not_effective"))


def test_undetermined_assessment_cannot_set_dates():
    engine = make_engine()
    engine.add_rule(rule())
    with pytest.raises(ServiceEffectError):
        engine.add_assessment(assessment(status="undetermined"))


def test_trigger_cannot_precede_effective_service():
    engine = make_engine()
    engine.add_rule(rule())
    earlier = datetime(2026, 12, 19, tzinfo=timezone.utc)
    with pytest.raises(ServiceEffectError):
        engine.add_assessment(assessment(trigger_at=earlier, effective_at=NOW))


def test_valid_reviewed_assessment_is_readable():
    engine = make_engine()
    engine.add_rule(rule())
    engine.add_assessment(assessment())
    result = engine.get_assessment("assessment-1")
    assert result["reviewer_determination_recorded"] is True
    assert result["deadline_trigger_calculated_by_engine"] is False


def test_rule_must_be_valid_on_assessed_date():
    engine = make_engine()
    item = rule()
    old = ServiceEffectRule(
        item.rule_id, item.jurisdiction_id, item.delivery_channel,
        item.proceeding_type, item.qualifying_event_types, item.act_id,
        item.provision_id, item.version_id, date(2020, 1, 1), date(2025, 1, 1),
        item.source_ref, item.source_sha256, item.source_excerpt,
        item.reviewed_by, item.reviewed_at,
    )
    engine.add_rule(old)
    with pytest.raises(ServiceEffectError):
        engine.add_assessment(assessment())


def test_append_only_assessment_records():
    engine = make_engine()
    engine.add_rule(rule())
    engine.add_assessment(assessment())
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with engine._connect() as db:
            db.execute(
                "UPDATE service_effect_assessments SET rationale = ? "
                "WHERE assessment_id = ?", ("tampered", "assessment-1"),
            )


def test_coverage_never_claims_verified_legal_effect():
    status = make_engine().coverage_status()
    assert status["legal_effect_verified"] is False
    assert status["jurisdictional_coverage_complete"] is False


def test_service_jurisdiction_must_match_rule():
    engine = make_engine()
    item = rule()
    foreign = ServiceEffectRule(
        item.rule_id, "SK", item.delivery_channel, item.proceeding_type,
        item.qualifying_event_types, item.act_id, item.provision_id,
        item.version_id, item.valid_from, item.valid_until, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    engine.add_rule(foreign)
    with pytest.raises(ServiceEffectError, match="jurisdictions"):
        engine.add_assessment(assessment())


def test_non_qualifying_delivery_event_rejected():
    evidence = LegalServiceDeliveryEvidenceEngine()
    evidence.add_service(ServiceRecord(
        "service-1", "CZ", "case-1", "decision-1", HASH, "recipient-1",
        "data_box", "court-1", "service-proof", HASH, "service excerpt",
        "reviewer", NOW,
    ))
    evidence.add_event(ServiceEvent(
        "event-1", "service-1", "opened", NOW, NOW, "message-1",
        "event-proof", HASH, "opened excerpt", "reviewer", NOW,
    ))
    engine = LegalServiceEffectAndDeadlineTriggerEngine(evidence)
    engine.add_rule(rule())
    with pytest.raises(ServiceEffectError, match="qualifying"):
        engine.add_assessment(assessment())
