from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_transitional_provisions import (
    LegalTransitionalProvisionEngine,
    TransitionalProvision,
)


def setup(tmp_path, rights="permitted", jurisdiction="CZ"):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    source = archive.archive(
        RawLegalDocument(
            jurisdiction_id=jurisdiction,
            source_id="official",
            external_document_id="law.pdf",
            source_url="https://example.gov.cz/law.pdf",
            rights_status=rights,
        ),
        b"official source document bytes",
    )
    engine = LegalTransitionalProvisionEngine(archive, ":memory:")
    return archive, source, engine


def item(source, **overrides):
    values = {
        "jurisdiction_id": "CZ",
        "act_id": "1/2026",
        "provision_id": "cl-5",
        "transition_type": "pending_proceedings",
        "text_excerpt": "Řízení zahájená přede dnem účinnosti se dokončí...",
        "applies_to": "Proceedings commenced before the effective date",
        "effective_from": "2026-01-01",
        "effective_until": None,
        "source_archive_id": source["archive_id"],
        "extraction_method": "manual_verified_transcription",
        "reviewed_by": "reviewer-1",
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
        "related_act_id": None,
        "relation_id": None,
        "notes": None,
    }
    values.update(overrides)
    return TransitionalProvision(**values)


def test_adds_and_lists_evidence_linked_transition(tmp_path):
    _, source, engine = setup(tmp_path)
    saved = engine.add(item(source))
    listed = engine.list_for_act("CZ", "1/2026")
    assert len(listed) == 1
    assert listed[0]["record_id"] == saved["record_id"]
    assert listed[0]["source_sha256"] == source["content_sha256"]


def test_effective_on_uses_half_open_interval(tmp_path):
    _, source, engine = setup(tmp_path)
    engine.add(item(source, effective_from="2026-01-01", effective_until="2026-02-01"))
    assert len(engine.effective_on("CZ", "1/2026", "2026-01-31")) == 1
    assert engine.effective_on("CZ", "1/2026", "2026-02-01") == []


def test_rejects_overlapping_provision_intervals(tmp_path):
    _, source, engine = setup(tmp_path)
    engine.add(item(source, effective_from="2026-01-01", effective_until="2026-03-01"))
    with pytest.raises(ValueError, match="overlaps"):
        engine.add(item(source, effective_from="2026-02-01", effective_until=None))


def test_rejects_unpermitted_source(tmp_path):
    _, source, engine = setup(tmp_path, rights="restricted")
    with pytest.raises(PermissionError):
        engine.add(item(source))


def test_rejects_cross_jurisdiction_source(tmp_path):
    _, source, engine = setup(tmp_path, jurisdiction="SK")
    with pytest.raises(ValueError, match="jurisdiction"):
        engine.add(item(source))


def test_rejects_invalid_transition_type(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(ValueError, match="transition_type"):
        engine.add(item(source, transition_type="automatic_legal_conclusion"))


def test_rejects_naive_review_timestamp(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(ValueError, match="timezone-aware"):
        engine.add(item(source, reviewed_at="2026-01-01T10:00:00"))


def test_verifies_archive_source_bytes(tmp_path):
    _, source, engine = setup(tmp_path)
    engine.add(item(source))
    result = engine.verify_source_links("CZ", "1/2026")
    assert result["source_records_verified"] == 1
    assert result["source_integrity_verified"] is True
    assert result["legal_effect_verified"] is False


def test_empty_source_verification_does_not_claim_success(tmp_path):
    _, _, engine = setup(tmp_path)
    result = engine.verify_source_links("CZ", "1/2026")
    assert result["record_count"] == 0
    assert result["source_integrity_verified"] is False


def test_flags_archive_tampering(tmp_path):
    archive, source, engine = setup(tmp_path)
    engine.add(item(source))
    record = archive.get(source["archive_id"])
    archive._object_path(record["content_sha256"]).write_bytes(b"tampered")
    result = engine.verify_source_links("CZ", "1/2026")
    assert result["source_integrity_verified"] is False
    assert result["findings"][0]["code"] == "SOURCE_READ_OR_INTEGRITY_FAILURE"
