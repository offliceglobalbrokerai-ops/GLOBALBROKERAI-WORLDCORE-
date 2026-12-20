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



def test_traces_predecessor_successor_lineage_from_either_end():
    engine = LegalCourtStructureEngine()
    engine.add_court(court("historic-land-court"))
    engine.add_court(court("regional-court"))
    engine.add_court(court("current-regional-court"))
    first = CourtRelation(
        "succession-1", "historic-land-court", "regional-court",
        "predecessor_of", date(1850, 1, 1), date(1948, 1, 1),
        "archive-source-1", HASH, "reviewer", REVIEWED
    )
    second = CourtRelation(
        "succession-2", "regional-court", "current-regional-court",
        "reorganized_as", date(1948, 1, 1), None,
        "archive-source-2", HASH, "reviewer", REVIEWED
    )
    engine.add_relation(first)
    engine.add_relation(second)
    from_old = engine.trace_historical_lineage("historic-land-court")
    from_new = engine.trace_historical_lineage("current-regional-court")
    assert [item["relation_id"] for item in from_old] == [
        "succession-1", "succession-2"
    ]
    assert [item["relation_id"] for item in from_new] == [
        "succession-1", "succession-2"
    ]


def test_lineage_requires_registered_court():
    engine = LegalCourtStructureEngine()
    with pytest.raises(CourtStructureError):
        engine.trace_historical_lineage("not-registered")


def test_supports_merge_split_and_rename_relation_types():
    engine = LegalCourtStructureEngine()
    for court_id in ("court-a", "court-b", "court-c", "court-d"):
        engine.add_court(court(court_id))
    relations = (
        CourtRelation("merge", "court-a", "court-c", "merged_into",
                      date(1900, 1, 1), None, "src", HASH, "reviewer", REVIEWED),
        CourtRelation("split", "court-c", "court-d", "split_into",
                      date(1920, 1, 1), None, "src", HASH, "reviewer", REVIEWED),
        CourtRelation("rename", "court-b", "court-c", "renamed_as",
                      date(1930, 1, 1), None, "src", HASH, "reviewer", REVIEWED),
    )
    for relation in relations:
        engine.add_relation(relation)
    assert len(engine.trace_historical_lineage("court-d")) == 3
