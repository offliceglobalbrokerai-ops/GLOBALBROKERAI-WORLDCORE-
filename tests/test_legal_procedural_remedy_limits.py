from datetime import date, datetime, timezone

import pytest

from worldcore.legal_procedural_remedy_limits import (
    LegalProceduralRemedyLimitsEngine,
    ProceduralCalendar,
    RemedyLimitAssessment,
    RemedyLimitError,
    RemedyLimitRule,
)

HASH = "d" * 64
REVIEWED = datetime(2026, 12, 20, tzinfo=timezone.utc)


def rule(rule_id="appeal-15d", start=date(2020, 1, 1), end=None):
    return RemedyLimitRule(
        rule_id, "CZ", "civil", "appeal", "service_of_written_decision",
        15, "calendar_days", "statutory_rule", "data_box",
        "extend_to_next_working_day", start, end, "act-1", "section-204",
        "version-2020", "law-source", HASH, "appeal period excerpt",
        "reviewer", REVIEWED, {"exceptions": ["special proceeding"]},
    )


def calendar(calendar_id="cz-2026"):
    return ProceduralCalendar(
        calendar_id, "CZ", "Czech public holidays", 2026,
        (date(2026, 1, 1), date(2026, 12, 25)),
        "calendar-source", HASH, "reviewer", REVIEWED,
    )


def assessment(assessment_id="assessment-1", calendar_id="cz-2026"):
    return RemedyLimitAssessment(
        assessment_id, "appeal-15d", date(2026, 3, 1), date(2026, 3, 2),
        date(2026, 3, 17), "reviewed_manual",
        "Counted under cited procedural rule; verified by reviewer",
        calendar_id, "reviewer", REVIEWED, "decision-source", HASH,
        "service and deadline determination excerpt",
    )


def test_add_rule_and_find_by_date():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_rule(rule())
    results = engine.find_rules("CZ", "appeal", "civil", "2026-01-01")
    assert len(results) == 1
    assert results[0]["deadline_calculation_automatic"] is False


def test_identical_rule_is_idempotent():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_rule(rule())
    engine.add_rule(rule())
    assert engine.coverage_status()["rule_records"] == 1


def test_conflicting_rule_duplicate_rejected():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_rule(rule())
    item = rule()
    bad = RemedyLimitRule(
        item.rule_id, item.jurisdiction_id, item.proceeding_type,
        item.remedy_type, item.triggering_event, 20, item.period_unit,
        item.computation_method, item.service_rule, item.non_working_day_rule,
        item.valid_from, item.valid_until, item.act_id, item.provision_id,
        item.version_id, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(RemedyLimitError):
        engine.add_rule(bad)


def test_invalid_period_unit_rejected():
    engine = LegalProceduralRemedyLimitsEngine()
    item = rule()
    bad = RemedyLimitRule(
        item.rule_id, item.jurisdiction_id, item.proceeding_type,
        item.remedy_type, item.triggering_event, 15, "unknown",
        item.computation_method, item.service_rule, item.non_working_day_rule,
        item.valid_from, item.valid_until, item.act_id, item.provision_id,
        item.version_id, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(RemedyLimitError):
        engine.add_rule(bad)


def test_invalid_non_working_day_rule_rejected():
    engine = LegalProceduralRemedyLimitsEngine()
    item = rule()
    bad = RemedyLimitRule(
        item.rule_id, item.jurisdiction_id, item.proceeding_type,
        item.remedy_type, item.triggering_event, item.period_value,
        item.period_unit, item.computation_method, item.service_rule,
        "guess", item.valid_from, item.valid_until, item.act_id,
        item.provision_id, item.version_id, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by,
        item.reviewed_at,
    )
    with pytest.raises(RemedyLimitError):
        engine.add_rule(bad)


def test_add_calendar_and_reject_wrong_year_date():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_calendar(calendar())
    bad = ProceduralCalendar(
        "bad", "CZ", "calendar", 2026, (date(2025, 12, 31),),
        "source", HASH, "reviewer", REVIEWED,
    )
    with pytest.raises(RemedyLimitError):
        engine.add_calendar(bad)


def test_identical_calendar_import_is_idempotent():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_calendar(calendar())
    engine.add_calendar(calendar())
    assert engine.coverage_status()["calendar_records"] == 1


def test_assessment_requires_existing_rule():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_calendar(calendar())
    with pytest.raises(RemedyLimitError):
        engine.add_assessment(assessment())


def test_add_and_read_reviewed_assessment():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_rule(rule())
    engine.add_calendar(calendar())
    engine.add_assessment(assessment())
    result = engine.get_assessment("assessment-1")
    assert result["calculated_due_date"] == "2026-03-17"


def test_calendar_jurisdiction_must_match_rule():
    engine = LegalProceduralRemedyLimitsEngine()
    engine.add_rule(rule())
    engine.add_calendar(ProceduralCalendar(
        "sk-2026", "SK", "Slovak calendar", 2026, (),
        "source", HASH, "reviewer", REVIEWED,
    ))
    with pytest.raises(RemedyLimitError):
        engine.add_assessment(assessment(calendar_id="sk-2026"))


def test_naive_review_timestamp_rejected():
    engine = LegalProceduralRemedyLimitsEngine()
    item = rule()
    bad = RemedyLimitRule(
        item.rule_id, item.jurisdiction_id, item.proceeding_type,
        item.remedy_type, item.triggering_event, item.period_value,
        item.period_unit, item.computation_method, item.service_rule,
        item.non_working_day_rule, item.valid_from, item.valid_until,
        item.act_id, item.provision_id, item.version_id, item.source_ref,
        item.source_sha256, item.source_excerpt, item.reviewed_by,
        datetime(2026, 1, 1),
    )
    with pytest.raises(RemedyLimitError):
        engine.add_rule(bad)


def test_coverage_never_claims_verified_calculation():
    status = LegalProceduralRemedyLimitsEngine().coverage_status()
    assert status["deadline_calculation_verified"] is False
    assert status["historical_coverage_complete"] is False
