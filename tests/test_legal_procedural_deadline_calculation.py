import sqlite3
from datetime import date, datetime, timezone

import pytest

from worldcore.legal_procedural_remedy_limits import (
    LegalProceduralRemedyLimitsEngine,
    ProceduralCalendar,
    RemedyLimitRule,
)
from worldcore.legal_service_delivery_evidence import (
    LegalServiceDeliveryEvidenceEngine,
    ServiceEvent,
    ServiceRecord,
)
from worldcore.legal_service_effect_and_deadline_trigger import (
    LegalServiceEffectAndDeadlineTriggerEngine,
    ServiceEffectAssessment,
    ServiceEffectRule,
)
from worldcore.legal_procedural_deadline_calculation import (
    DeadlineCalculationRequest,
    LegalProceduralDeadlineCalculationEngine,
    ProceduralDeadlineCalculationError,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
HASH = "a" * 64


def setup_engines(period_unit="calendar_days", period_value=10,
                  adjustment="no_extension", event_type="made_available"):
    evidence = LegalServiceDeliveryEvidenceEngine()
    evidence.add_service(ServiceRecord(
        "service-1", "CZ", "case-1", "decision-1", HASH, "recipient-1",
        "data_box", "court-1", "service-proof", HASH, "service excerpt",
        "reviewer", NOW,
    ))
    evidence.add_event(ServiceEvent(
        "event-1", "service-1", event_type, NOW, NOW, "message-1",
        "event-proof", HASH, "event excerpt", "reviewer", NOW,
    ))
    effect = LegalServiceEffectAndDeadlineTriggerEngine(evidence)
    effect.add_rule(ServiceEffectRule(
        "effect-rule", "CZ", "data_box", "civil", (event_type,),
        "act-service", "§17", "v1", date(2026, 1, 1), None,
        "official-service-rule", HASH, "service legal text", "reviewer", NOW,
    ))
    effect.add_assessment(ServiceEffectAssessment(
        "effect-assessment", "effect-rule", "service-1", "event-1",
        "effective", NOW, NOW, "reviewed", None, "review-source", HASH,
        "reviewed service excerpt", "reviewer", NOW,
    ))
    remedies = LegalProceduralRemedyLimitsEngine()
    remedies.add_rule(RemedyLimitRule(
        "remedy-rule", "CZ", "civil", "appeal", event_type,
        period_value, period_unit, "statutory_rule", "data_box", adjustment,
        date(2026, 1, 1), None, "act-procedure", "§10", "v1",
        "official-procedure-rule", HASH, "procedure text", "reviewer", NOW,
    ))
    engine = LegalProceduralDeadlineCalculationEngine(effect, evidence, remedies)
    return engine, remedies


def request(**changes):
    values = dict(
        calculation_id="calc-1",
        service_effect_assessment_id="effect-assessment",
        remedy_rule_id="remedy-rule",
        jurisdiction_id="CZ",
        proceeding_type="civil",
        remedy_type="appeal",
        counting_convention="calendar",
        start_day_included=False,
        calendar_id=None,
        reviewed_by="reviewer",
        reviewed_at=NOW,
        source_ref="calculation-review",
        source_sha256=HASH,
        source_excerpt="reviewed calculation basis",
    )
    values.update(changes)
    return DeadlineCalculationRequest(**values)


def test_calendar_day_calculation_excludes_trigger_day():
    engine, _ = setup_engines()
    result = engine.calculate(request())
    assert result["base_due_date"] == "2026-12-30"
    assert result["final_due_date"] == "2026-12-30"
    assert result["deadline_legally_confirmed"] is False


def test_inclusive_start_day_counts_trigger_date():
    engine, _ = setup_engines()
    result = engine.calculate(request(start_day_included=True))
    assert result["base_due_date"] == "2026-12-29"


def test_business_day_calculation_uses_reviewed_calendar():
    engine, remedies = setup_engines("business_days", 3)
    remedies.add_calendar(ProceduralCalendar(
        "calendar-2026", "CZ", "CZ 2026", 2026,
        (date(2026, 12, 24), date(2026, 12, 25)),
        "official-calendar", HASH, "reviewer", NOW,
    ))
    result = engine.calculate(request(
        counting_convention="business", calendar_id="calendar-2026"
    ))
    assert result["base_due_date"] == "2026-12-23"


def test_next_working_day_adjustment():
    engine, remedies = setup_engines(
        "calendar_days", 5, "extend_to_next_working_day"
    )
    remedies.add_calendar(ProceduralCalendar(
        "calendar-2026", "CZ", "CZ 2026", 2026,
        (date(2026, 12, 25),),
        "official-calendar", HASH, "reviewer", NOW,
    ))
    result = engine.calculate(request(calendar_id="calendar-2026"))
    assert result["base_due_date"] == "2026-12-25"
    assert result["final_due_date"] == "2026-12-28"


def test_special_non_working_rule_is_not_guessed():
    engine, _ = setup_engines(adjustment="special_rule")
    with pytest.raises(ProceduralDeadlineCalculationError, match="manual"):
        engine.calculate(request())


def test_undetermined_service_effect_blocks_calculation():
    evidence = LegalServiceDeliveryEvidenceEngine()
    evidence.add_service(ServiceRecord(
        "service-1", "CZ", "case-1", "decision-1", HASH, "recipient-1",
        "data_box", "court-1", "service-proof", HASH, "service excerpt",
        "reviewer", NOW,
    ))
    evidence.add_event(ServiceEvent(
        "event-1", "service-1", "made_available", NOW, NOW,
        "message-1", "event-proof", HASH, "event excerpt", "reviewer", NOW,
    ))
    effect = LegalServiceEffectAndDeadlineTriggerEngine(evidence)
    effect.add_rule(ServiceEffectRule(
        "effect-rule", "CZ", "data_box", "civil", ("made_available",),
        "act", "§1", "v1", date(2026, 1, 1), None,
        "source", HASH, "text", "reviewer", NOW,
    ))
    effect.add_assessment(ServiceEffectAssessment(
        "effect-assessment", "effect-rule", "service-1", "event-1",
        "undetermined", None, None, "unknown", None, "source", HASH,
        "text", "reviewer", NOW,
    ))
    remedies = LegalProceduralRemedyLimitsEngine()
    remedies.add_rule(RemedyLimitRule(
        "remedy-rule", "CZ", "civil", "appeal", "made_available", 10,
        "calendar_days", "statutory_rule", "data_box", "no_extension",
        date(2026, 1, 1), None, "act", "§2", "v1",
        "source", HASH, "text", "reviewer", NOW,
    ))
    engine = LegalProceduralDeadlineCalculationEngine(effect, evidence, remedies)
    with pytest.raises(ProceduralDeadlineCalculationError, match="effective-service"):
        engine.calculate(request())


def test_rule_must_match_jurisdiction_and_proceeding():
    engine, _ = setup_engines()
    with pytest.raises(ProceduralDeadlineCalculationError, match="matching"):
        engine.calculate(request(jurisdiction_id="SK"))


def test_unknown_calendar_is_rejected():
    engine, _ = setup_engines("business_days", 2)
    with pytest.raises(ProceduralDeadlineCalculationError):
        engine.calculate(request(
            counting_convention="business", calendar_id="missing-calendar"
        ))


def test_duplicate_calculation_is_idempotent():
    engine, _ = setup_engines()
    first = engine.calculate(request())
    second = engine.calculate(request())
    assert first["calculation_sha256"] == second["calculation_sha256"]


def test_calculation_records_are_append_only():
    engine, _ = setup_engines()
    engine.calculate(request())
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        with engine._connect() as db:
            db.execute(
                "UPDATE procedural_deadline_calculations SET final_due_date = ? "
                "WHERE calculation_id = ?", ("2099-01-01", "calc-1"),
            )


def test_exception_instruction_requires_manual_review_status():
    engine, _ = setup_engines()
    result = engine.calculate(request(exception_instruction="Check suspension order"))
    assert result["calculation_status"] == "manual_review_required"



def test_single_year_calendar_cannot_cover_cross_year_deadline():
    engine, remedies = setup_engines("business_days", 10)
    remedies.add_calendar(ProceduralCalendar(
        "calendar-2026", "CZ", "CZ 2026", 2026, (),
        "official-calendar", HASH, "reviewer", NOW,
    ))
    with pytest.raises(ProceduralDeadlineCalculationError, match="crossing calendar years"):
        engine.calculate(request(
            counting_convention="business", calendar_id="calendar-2026"
        ))
