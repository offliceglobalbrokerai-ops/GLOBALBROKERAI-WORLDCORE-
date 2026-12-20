from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_case_law_intelligence import (
    CourtDecision,
    DecisionComponent,
    DecisionRelation,
    LegalCaseLawIntelligence,
)


def setup(tmp_path, jurisdiction="CZ"):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    text = (
        "Court decision official source. Headnote: statutory interpretation. "
        "Reasoning: the court considered the cited provision. Relation: follows prior case."
    )
    source = archive.archive(
        RawLegalDocument(
            jurisdiction_id=jurisdiction,
            source_id="official-court",
            external_document_id="decision.pdf",
            source_url="https://court.example.cz/decision.pdf",
            rights_status="permitted",
        ),
        text.encode("utf-8"),
    )
    engine = LegalCaseLawIntelligence(archive, ":memory:")
    return archive, source, engine, text


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def decision(source, decision_id="decision-1", **overrides):
    values = {
        "jurisdiction_id": "CZ",
        "court_id": "CZ-SC",
        "court_name": "Supreme Court",
        "decision_id": decision_id,
        "docket_number": "25 Cdo 100/2026",
        "decision_date": "2026-04-12",
        "title": "Decision on statutory interpretation",
        "archive_id": source["archive_id"],
        "source_excerpt": "Court decision official source.",
        "reviewed_by": "reviewer",
        "reviewed_at": timestamp(),
        "publication_status": "published",
        "external_url": "https://court.example.cz/decision/1",
        "language": "cs",
    }
    values.update(overrides)
    return CourtDecision(**values)


def test_registers_decision_and_evidence_linked_headnote(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    record = engine.add_decision(decision(source))
    component = engine.add_component(DecisionComponent(
        decision_record_id=record["record_id"],
        component_type="headnote",
        text="Statutory interpretation.",
        archive_id=source["archive_id"],
        source_excerpt="Headnote: statutory interpretation.",
        reviewed_by="reviewer",
        reviewed_at=timestamp(),
    ))
    assert component["component_type"] == "headnote"
    assert engine.list_decisions("CZ")[0]["record_id"] == record["record_id"]


def test_decision_import_is_idempotent(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    first = engine.add_decision(decision(source))
    second = engine.add_decision(decision(source))
    assert first["record_id"] == second["record_id"]


def test_rejects_invalid_decision_date(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    with pytest.raises(ValueError, match="decision_date"):
        engine.add_decision(decision(source, decision_date="12-04-2026"))


def test_rejects_unpermitted_source(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    source = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ", source_id="court",
            external_document_id="restricted.pdf",
            source_url="https://court.example.cz/restricted.pdf",
            rights_status="restricted",
        ),
        b"Restricted court decision.",
    )
    engine = LegalCaseLawIntelligence(archive, ":memory:")
    with pytest.raises(PermissionError):
        engine.add_decision(decision(source))


def test_component_requires_existing_decision(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    with pytest.raises(LookupError, match="decision"):
        engine.add_component(DecisionComponent(
            decision_record_id="missing",
            component_type="reasoning",
            text="Reasoning text",
            archive_id=source["archive_id"],
            source_excerpt="Reasoning:",
            reviewed_by="reviewer",
            reviewed_at=timestamp(),
        ))


def test_decision_excerpt_must_exist_in_archived_source(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    with pytest.raises(ValueError, match="source_excerpt"):
        engine.add_decision(decision(
            source, source_excerpt="This is not present in the archive."
        ))


def test_component_excerpt_must_exist_in_archived_source(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    record = engine.add_decision(decision(source))
    with pytest.raises(ValueError, match="source_excerpt"):
        engine.add_component(DecisionComponent(
            decision_record_id=record["record_id"],
            component_type="reasoning",
            text="Reasoning text",
            archive_id=source["archive_id"],
            source_excerpt="This text is not in the source.",
            reviewed_by="reviewer",
            reviewed_at=timestamp(),
        ))


def test_rejects_unknown_component_type(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    record = engine.add_decision(decision(source))
    with pytest.raises(ValueError, match="component_type"):
        engine.add_component(DecisionComponent(
            decision_record_id=record["record_id"],
            component_type="invented",
            text="Text",
            archive_id=source["archive_id"],
            source_excerpt="Court decision official source.",
            reviewed_by="reviewer",
            reviewed_at=timestamp(),
        ))


def test_rejects_self_relation(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    record = engine.add_decision(decision(source))
    with pytest.raises(ValueError, match="itself"):
        engine.add_relation(DecisionRelation(
            jurisdiction_id="CZ",
            source_decision_id=record["record_id"],
            target_decision_id=record["record_id"],
            relation_type="follows",
            archive_id=source["archive_id"],
            source_excerpt="Relation: follows prior case.",
            reviewed_by="reviewer",
            reviewed_at=timestamp(),
        ))


def test_adds_reviewed_relation_between_decisions(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    first = engine.add_decision(decision(source, "decision-1"))
    second = engine.add_decision(decision(
        source, "decision-2", docket_number="26 Cdo 200/2026"
    ))
    relation = engine.add_relation(DecisionRelation(
        jurisdiction_id="CZ",
        source_decision_id=first["record_id"],
        target_decision_id=second["record_id"],
        relation_type="follows",
        archive_id=source["archive_id"],
        source_excerpt="Relation: follows prior case.",
        reviewed_by="reviewer",
        reviewed_at=timestamp(),
        relation_date="2026-05-01",
    ))
    assert relation["relation_type"] == "follows"
    assert len(engine.list_relations("CZ", first["record_id"])) == 1


def test_rejects_cross_jurisdiction_decision_relation(tmp_path):
    archive, source, engine, _ = setup(tmp_path)
    foreign = archive.archive(
        RawLegalDocument(
            jurisdiction_id="SK",
            source_id="sk-court",
            external_document_id="sk-decision.pdf",
            source_url="https://court.example.sk/decision.pdf",
            rights_status="permitted",
        ),
        b"Slovak decision source.",
    )
    foreign_decision = engine.add_decision(decision(
        foreign, "sk-decision", jurisdiction_id="SK",
        court_id="SK-SC", court_name="Supreme Court SK",
        docket_number="1 Cdo 1/2026",
        source_excerpt="Slovak decision source.",
    ))
    local = engine.add_decision(decision(source, "cz-decision"))
    with pytest.raises(ValueError, match="jurisdiction"):
        engine.add_relation(DecisionRelation(
            jurisdiction_id="CZ",
            source_decision_id=local["record_id"],
            target_decision_id=foreign_decision["record_id"],
            relation_type="follows",
            archive_id=source["archive_id"],
            source_excerpt="Relation: follows prior case.",
            reviewed_by="reviewer",
            reviewed_at=timestamp(),
        ))


def test_verifies_archive_hash_and_excerpt_provenance(tmp_path):
    _, source, engine, _ = setup(tmp_path)
    record = engine.add_decision(decision(source))
    engine.add_component(DecisionComponent(
        decision_record_id=record["record_id"],
        component_type="headnote",
        text="Statutory interpretation.",
        archive_id=source["archive_id"],
        source_excerpt="Headnote: statutory interpretation.",
        reviewed_by="reviewer",
        reviewed_at=timestamp(),
    ))
    result = engine.verify_sources("CZ")
    assert result["evidence_records_count"] == 2
    assert result["source_records_verified"] == 2
    assert result["source_integrity_verified"] is True
    assert result["precedential_force_verified"] is False


def test_empty_registry_does_not_claim_complete_coverage(tmp_path):
    _, _, engine, _ = setup(tmp_path)
    result = engine.verify_sources("CZ")
    assert result["source_integrity_verified"] is False
    assert result["case_law_coverage_complete"] is False
