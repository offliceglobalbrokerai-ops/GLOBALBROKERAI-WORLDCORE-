from datetime import date, datetime, timezone

import pytest

from worldcore.legal_court_structure import (
    Court,
    CourtRelation,
    CourtStructureError,
    CourtVersion,
    LegalCourtStructureEngine,
)

HASH = "a" * 64
REVIEWED = datetime(2026, 12, 20, tzinfo=timezone.utc)


def court(court_id="cz-supreme", jurisdiction="CZ"):
    return Court(court_id, jurisdiction, "Supreme Court", "supreme", "national",
                 "law-1", "https://example.test/law", "permitted")


def version(version_id="v1", start=date(2000, 1, 1), end=None):
    return CourtVersion(version_id, "cz-supreme", start, end, "Czechia",
                         ("civil", "criminal"), ("appeal",), "law-1", HASH,
                         "reviewer", REVIEWED)


def test_add_and_list_court():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    assert engine.list_courts("CZ")[0]["court_id"] == "cz-supreme"


def test_identical_court_import_is_idempotent():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    engine.add_court(court())
    assert len(engine.list_courts("CZ")) == 1


def test_conflicting_court_duplicate_rejected():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    with pytest.raises(CourtStructureError):
        engine.add_court(court().__class__(
            "cz-supreme", "CZ", "Different name", "supreme", "national",
            "law-1", "https://example.test/law"
        ))


def test_add_version_and_resolve_historical_date():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    engine.add_version(version())
    assert engine.court_at("cz-supreme", "2020-01-01")["version_id"] == "v1"


def test_half_open_version_interval():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    engine.add_version(version("old", date(2000, 1, 1), date(2010, 1, 1)))
    engine.add_version(version("new", date(2010, 1, 1)))
    assert engine.court_at("cz-supreme", "2010-01-01")["version_id"] == "new"


def test_overlapping_versions_rejected():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    engine.add_version(version("v1", date(2000, 1, 1), date(2015, 1, 1)))
    with pytest.raises(CourtStructureError):
        engine.add_version(version("v2", date(2010, 1, 1)))


def test_naive_review_timestamp_rejected():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    item = version()
    bad = CourtVersion(
        item.version_id, item.court_id, item.valid_from, item.valid_until,
        item.territorial_scope, item.subject_matter, item.functional_competence,
        item.source_ref, item.source_sha256, item.reviewed_by, datetime(2026, 1, 1)
    )
    with pytest.raises(CourtStructureError):
        engine.add_version(bad)


def test_cross_jurisdiction_relation_rejected():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    engine.add_court(court("sk-supreme", "SK"))
    relation = CourtRelation("r1", "cz-supreme", "sk-supreme", "appeal_from",
                             date(2000, 1, 1), None, "law-1", HASH,
                             "reviewer", REVIEWED)
    with pytest.raises(CourtStructureError):
        engine.add_relation(relation)


def test_relation_requires_both_courts():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    relation = CourtRelation("r1", "cz-supreme", "missing", "appeal_from",
                             date(2000, 1, 1), None, "law-1", HASH,
                             "reviewer", REVIEWED)
    with pytest.raises(CourtStructureError):
        engine.add_relation(relation)


def test_relation_is_visible_only_in_its_interval():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    engine.add_court(court("cz-regional"))
    relation = CourtRelation("r1", "cz-supreme", "cz-regional",
                             "organizational_parent", date(2000, 1, 1),
                             date(2010, 1, 1), "law-1", HASH, "reviewer", REVIEWED)
    engine.add_relation(relation)
    assert len(engine.list_relations("cz-regional", "2005-01-01")) == 1
    assert engine.list_relations("cz-regional", "2010-01-01") == []


def test_source_hash_must_be_sha256_hex():
    engine = LegalCourtStructureEngine()
    engine.add_court(court())
    item = version()
    bad = CourtVersion(
        item.version_id, item.court_id, item.valid_from, item.valid_until,
        item.territorial_scope, item.subject_matter, item.functional_competence,
        item.source_ref, "not-a-hash", item.reviewed_by, item.reviewed_at
    )
    with pytest.raises(CourtStructureError):
        engine.add_version(bad)


def test_coverage_never_claims_completeness():
    status = LegalCourtStructureEngine().coverage_status()
    assert status["court_structure_complete"] is False
    assert status["competence_legally_verified"] is False
