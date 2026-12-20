from datetime import date, datetime, timezone

import pytest

from worldcore.legal_court_decision_routing import (
    CourtRoute,
    CourtRoutingError,
    LegalCourtDecisionRoutingEngine,
    RouteStep,
)

HASH = "c" * 64
REVIEWED = datetime(2026, 12, 20, tzinfo=timezone.utc)


def route(route_id="route-1", start=date(2000, 1, 1), end=None):
    return CourtRoute(
        route_id, "CZ", "district-court", "regional-court", "appeal",
        "civil", "first_instance_decision", "appeal", start, end,
        "law-source", HASH, "appeal route excerpt", "reviewer", REVIEWED,
        {"filing_channel": "through_originating_court"},
    )


def step(step_id="step-1", sequence=1):
    return RouteStep(
        step_id, "route-1", sequence, "File appeal", "party",
        "appeal_submission", "law-source", HASH, "filing step excerpt",
        "reviewer", REVIEWED,
    )


def test_add_and_find_route():
    engine = LegalCourtDecisionRoutingEngine()
    engine.add_route(route())
    result = engine.find_routes("CZ", "civil", "first_instance_decision", "2020-01-01")
    assert result["route_count"] == 1
    assert result["route_applicability_determined"] is False


def test_identical_route_import_is_idempotent():
    engine = LegalCourtDecisionRoutingEngine()
    engine.add_route(route())
    engine.add_route(route())
    assert engine.coverage_status()["route_records"] == 1


def test_conflicting_duplicate_route_rejected():
    engine = LegalCourtDecisionRoutingEngine()
    engine.add_route(route())
    item = route()
    bad = CourtRoute(
        item.route_id, item.jurisdiction_id, item.source_court_id,
        item.target_court_id, item.route_type, item.proceeding_type,
        item.procedural_stage, item.remedy_type, item.valid_from,
        item.valid_until, item.source_ref, item.source_sha256,
        "different excerpt", item.reviewed_by, item.reviewed_at, item.conditions,
    )
    with pytest.raises(CourtRoutingError):
        engine.add_route(bad)


def test_invalid_route_type_rejected():
    engine = LegalCourtDecisionRoutingEngine()
    item = route()
    bad = CourtRoute(
        item.route_id, item.jurisdiction_id, item.source_court_id,
        item.target_court_id, "unknown", item.proceeding_type,
        item.procedural_stage, item.remedy_type, item.valid_from,
        item.valid_until, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(CourtRoutingError):
        engine.add_route(bad)


def test_same_source_and_target_court_rejected():
    engine = LegalCourtDecisionRoutingEngine()
    item = route()
    bad = CourtRoute(
        item.route_id, item.jurisdiction_id, item.source_court_id,
        item.source_court_id, item.route_type, item.proceeding_type,
        item.procedural_stage, item.remedy_type, item.valid_from,
        item.valid_until, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(CourtRoutingError):
        engine.add_route(bad)


def test_route_step_requires_existing_route():
    engine = LegalCourtDecisionRoutingEngine()
    with pytest.raises(CourtRoutingError):
        engine.add_step(step())


def test_add_ordered_route_steps_and_read_them():
    engine = LegalCourtDecisionRoutingEngine()
    engine.add_route(route())
    engine.add_step(step("second", 2))
    engine.add_step(step("first", 1))
    result = engine.get_route("route-1", "2020-01-01")
    assert [item["sequence_number"] for item in result["steps"]] == [1, 2]


def test_duplicate_step_id_conflict_rejected():
    engine = LegalCourtDecisionRoutingEngine()
    engine.add_route(route())
    engine.add_step(step())
    bad = RouteStep(
        "step-1", "route-1", 1, "Different action", "party",
        "appeal_submission", "law-source", HASH, "excerpt",
        "reviewer", REVIEWED,
    )
    with pytest.raises(CourtRoutingError):
        engine.add_step(bad)


def test_route_date_uses_half_open_interval():
    engine = LegalCourtDecisionRoutingEngine()
    engine.add_route(route("old", date(2000, 1, 1), date(2010, 1, 1)))
    engine.add_route(route("new", date(2010, 1, 1)))
    assert engine.get_route("old", "2010-01-01") is None
    assert engine.get_route("new", "2010-01-01") is not None


def test_naive_review_timestamp_rejected():
    engine = LegalCourtDecisionRoutingEngine()
    item = route()
    bad = CourtRoute(
        item.route_id, item.jurisdiction_id, item.source_court_id,
        item.target_court_id, item.route_type, item.proceeding_type,
        item.procedural_stage, item.remedy_type, item.valid_from,
        item.valid_until, item.source_ref, item.source_sha256,
        item.source_excerpt, item.reviewed_by, datetime(2026, 1, 1),
    )
    with pytest.raises(CourtRoutingError):
        engine.add_route(bad)


def test_bad_hash_is_rejected():
    engine = LegalCourtDecisionRoutingEngine()
    item = route()
    bad = CourtRoute(
        item.route_id, item.jurisdiction_id, item.source_court_id,
        item.target_court_id, item.route_type, item.proceeding_type,
        item.procedural_stage, item.remedy_type, item.valid_from,
        item.valid_until, item.source_ref, "bad", item.source_excerpt,
        item.reviewed_by, item.reviewed_at,
    )
    with pytest.raises(CourtRoutingError):
        engine.add_route(bad)


def test_coverage_never_claims_complete_paths():
    status = LegalCourtDecisionRoutingEngine().coverage_status()
    assert status["procedural_paths_complete"] is False
    assert status["admissibility_legally_verified"] is False
