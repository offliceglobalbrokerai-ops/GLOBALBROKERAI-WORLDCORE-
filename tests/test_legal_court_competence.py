from datetime import date, datetime, timezone

import pytest

from worldcore.legal_court_competence import (
    CompetenceRelation,
    CompetenceRule,
    CourtCompetenceError,
    LegalCourtCompetenceEngine,
)

HASH = "b" * 64
REVIEWED = datetime(2026, 12, 20, tzinfo=timezone.utc)


def rule(rule_id="r1", start=date(2000, 1, 1), end=None):
    return CompetenceRule(
        rule_id, "CZ", "cz-regional", "subject_matter", "civil",
        "contract", "CZ-MSK", "first_instance", start, end, "law-source",
        HASH, "court competence excerpt", "reviewer", REVIEWED,
        {"exceptions": ["special statutory venue"]},
    )


def test_add_rule_and_return_candidate():
    engine = LegalCourtCompetenceEngine()
    engine.add_rule(rule())
    result = engine.candidates("CZ", "2020-01-01", "civil", "contract",
                               "CZ-MSK", "first_instance")
    assert result["candidate_count"] == 1
    assert result["legal_competence_determined"] is False
    assert result["candidates"][0]["exception_metadata"]["exceptions"]


def test_identical_rule_import_is_idempotent():
    engine = LegalCourtCompetenceEngine()
    engine.add_rule(rule())
    engine.add_rule(rule())
    assert engine.coverage_status()["rule_records"] == 1


def test_conflicting_duplicate_rule_rejected():
    engine = LegalCourtCompetenceEngine()
    engine.add_rule(rule())
    with pytest.raises(CourtCompetenceError):
        engine.add_rule(rule().__class__(
            "r1", "CZ", "cz-regional", "subject_matter", "civil",
            "contract", "CZ-MSK", "first_instance", date(2000, 1, 1),
            None, "law-source", HASH, "different excerpt", "reviewer",
            REVIEWED, {},
        ))


def test_overlapping_rule_interval_rejected():
    engine = LegalCourtCompetenceEngine()
    engine.add_rule(rule("old", date(2000, 1, 1), date(2010, 1, 1)))
    with pytest.raises(CourtCompetenceError):
        engine.add_rule(rule("new", date(2009, 1, 1)))


def test_adjacent_rule_intervals_are_allowed():
    engine = LegalCourtCompetenceEngine()
    engine.add_rule(rule("old", date(2000, 1, 1), date(2010, 1, 1)))
    engine.add_rule(rule("new", date(2010, 1, 1)))
    result = engine.candidates("CZ", "2010-01-01", "civil", "contract",
                               "CZ-MSK", "first_instance")
    assert [item["rule_id"] for item in result["candidates"]] == ["new"]


def test_wrong_date_or_scope_returns_no_candidate():
    engine = LegalCourtCompetenceEngine()
    engine.add_rule(rule())
    result = engine.candidates("CZ", "1999-12-31", "civil", "contract",
                               "CZ-MSK", "first_instance")
    assert result["candidate_count"] == 0


def test_unknown_rule_type_rejected():
    engine = LegalCourtCompetenceEngine()
    item = rule()
    bad = CompetenceRule(
        item.rule_id, item.jurisdiction_id, item.court_id, "unknown",
        item.subject_matter, item.case_category, item.territorial_scope,
        item.procedural_stage, item.valid_from, item.valid_until,
        item.source_ref, item.source_sha256, item.source_excerpt,
        item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(CourtCompetenceError):
        engine.add_rule(bad)


def test_naive_review_timestamp_rejected():
    engine = LegalCourtCompetenceEngine()
    item = rule()
    bad = CompetenceRule(
        item.rule_id, item.jurisdiction_id, item.court_id,
        item.competence_type, item.subject_matter, item.case_category,
        item.territorial_scope, item.procedural_stage, item.valid_from,
        item.valid_until, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, datetime(2026, 1, 1),
    )
    with pytest.raises(CourtCompetenceError):
        engine.add_rule(bad)


def test_add_and_list_historical_relation():
    engine = LegalCourtCompetenceEngine()
    item = CompetenceRelation(
        "rel1", "CZ", "cz-district", "cz-regional", "appeal_to",
        date(2000, 1, 1), None, "law-source", HASH, "appeal excerpt",
        "reviewer", REVIEWED,
    )
    engine.add_relation(item)
    assert len(engine.list_relations("CZ", "cz-district", "2020-01-01")) == 1


def test_unknown_relation_type_rejected():
    engine = LegalCourtCompetenceEngine()
    item = CompetenceRelation(
        "rel1", "CZ", "cz-district", "cz-regional", "invented",
        date(2000, 1, 1), None, "law-source", HASH, "excerpt",
        "reviewer", REVIEWED,
    )
    with pytest.raises(CourtCompetenceError):
        engine.add_relation(item)


def test_bad_source_hash_rejected():
    engine = LegalCourtCompetenceEngine()
    item = rule()
    bad = CompetenceRule(
        item.rule_id, item.jurisdiction_id, item.court_id,
        item.competence_type, item.subject_matter, item.case_category,
        item.territorial_scope, item.procedural_stage, item.valid_from,
        item.valid_until, item.source_ref, "bad", item.source_excerpt,
        item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(CourtCompetenceError):
        engine.add_rule(bad)


def test_coverage_never_claims_legal_completeness():
    status = LegalCourtCompetenceEngine().coverage_status()
    assert status["competence_legally_determined"] is False
    assert status["historical_coverage_complete"] is False
