from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_deadline_obligation import (
    DeadlineDetermination,
    DeadlineEvent,
    LegalDeadlineObligationEngine,
    LegalObligation,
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
        b"official legal source bytes",
    )
    engine = LegalDeadlineObligationEngine(archive, ":memory:")
    return archive, source, engine


def reviewed_at():
    return datetime.now(timezone.utc).isoformat()


def obligation(source, **overrides):
    values = {
        "jurisdiction_id": "CZ",
        "act_id": "1/2026",
        "provision_id": "cl-10",
        "obligation_type": "filing",
        "title": "Submit a required filing",
        "applies_to": "Persons described by the cited provision",
        "trigger_description": "Receipt of the specified decision",
        "deadline_basis": "Deadline stated in the reviewed source",
        "deadline_unit": "calendar_days",
        "effective_from": "2026-01-01",
        "effective_until": None,
        "source_archive_id": source["archive_id"],
        "source_excerpt": "The filing shall be submitted within the stated period.",
        "extraction_method": "manual_verified_transcription",
        "reviewed_by": "reviewer-1",
        "reviewed_at": reviewed_at(),
        "version_id": "version-2026-01",
        "notes": None,
    }
    values.update(overrides)
    return LegalObligation(**values)


def determination(source, obligation_id, **overrides):
    values = {
        "obligation_record_id": obligation_id,
        "trigger_date": "2026-03-01",
        "due_date": "2026-03-31",
        "calculation_method": "manual_review",
        "calculation_basis": "Due date supplied after checking the applicable rule.",
        "reviewed_by": "reviewer-2",
        "reviewed_at": reviewed_at(),
        "source_archive_id": source["archive_id"],
        "source_excerpt": "The filing shall be submitted within the stated period.",
        "notes": None,
    }
    values.update(overrides)
    return DeadlineDetermination(**values)


def test_adds_and_lists_obligation_with_source_hash(tmp_path):
    _, source, engine = setup(tmp_path)
    saved = engine.add_obligation(obligation(source))
    listed = engine.list_obligations("CZ", "1/2026", "cl-10")
    assert len(listed) == 1
    assert listed[0]["record_id"] == saved["record_id"]
    assert listed[0]["source_sha256"] == source["content_sha256"]


def test_duplicate_obligation_import_is_idempotent(tmp_path):
    _, source, engine = setup(tmp_path)
    first = engine.add_obligation(obligation(source))
    second = engine.add_obligation(obligation(source))
    assert first["record_id"] == second["record_id"]


def test_rejects_unknown_deadline_unit(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(ValueError, match="deadline_unit"):
        engine.add_obligation(obligation(source, deadline_unit="guess_from_text"))


def test_rejects_unpermitted_obligation_source(tmp_path):
    _, source, engine = setup(tmp_path, rights="restricted")
    with pytest.raises(PermissionError):
        engine.add_obligation(obligation(source))


def test_rejects_cross_jurisdiction_obligation_source(tmp_path):
    _, source, engine = setup(tmp_path, jurisdiction="SK")
    with pytest.raises(ValueError, match="jurisdiction"):
        engine.add_obligation(obligation(source))


def test_records_explicitly_reviewed_deadline_determination(tmp_path):
    _, source, engine = setup(tmp_path)
    saved = engine.add_obligation(obligation(source))
    result = engine.add_determination(determination(source, saved["record_id"]))
    assert result["due_date"] == "2026-03-31"
    assert engine.list_determinations(saved["record_id"])[0]["determination_id"] == (
        result["determination_id"]
    )


def test_rejects_determination_for_unknown_obligation(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(LookupError, match="obligation"):
        engine.add_determination(determination(source, "missing-obligation"))


def test_records_deadline_extension_without_calculating_it(tmp_path):
    _, source, engine = setup(tmp_path)
    saved = engine.add_obligation(obligation(source))
    determined = engine.add_determination(
        determination(source, saved["record_id"])
    )
    event = engine.add_event(DeadlineEvent(
        determination_id=determined["determination_id"],
        event_type="extension",
        event_date="2026-03-20",
        resulting_due_date="2026-04-15",
        explanation="New due date recorded from separately reviewed decision.",
        source_archive_id=source["archive_id"],
        source_excerpt="The period is extended to the stated date.",
        reviewed_by="reviewer-3",
        reviewed_at=reviewed_at(),
    ))
    assert event["resulting_due_date"] == "2026-04-15"
    assert len(engine.list_events(determined["determination_id"])) == 1


def test_rejects_unknown_deadline_event_type(tmp_path):
    _, source, engine = setup(tmp_path)
    saved = engine.add_obligation(obligation(source))
    determined = engine.add_determination(
        determination(source, saved["record_id"])
    )
    with pytest.raises(ValueError, match="event_type"):
        engine.add_event(DeadlineEvent(
            determination_id=determined["determination_id"],
            event_type="automatic_extension",
            event_date="2026-03-20",
            resulting_due_date="2026-04-15",
            explanation="Unsupported event.",
            source_archive_id=source["archive_id"],
            source_excerpt="Source excerpt.",
            reviewed_by="reviewer-3",
            reviewed_at=reviewed_at(),
        ))


def test_rejects_naive_review_timestamp(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(ValueError, match="timezone-aware"):
        engine.add_obligation(obligation(source, reviewed_at="2026-01-01T10:00:00"))


def test_verifies_all_source_links(tmp_path):
    _, source, engine = setup(tmp_path)
    saved = engine.add_obligation(obligation(source))
    determined = engine.add_determination(
        determination(source, saved["record_id"])
    )
    engine.add_event(DeadlineEvent(
        determination_id=determined["determination_id"],
        event_type="correction",
        event_date="2026-03-21",
        resulting_due_date="2026-04-01",
        explanation="Reviewed correction recorded.",
        source_archive_id=source["archive_id"],
        source_excerpt="The corrected date is stated here.",
        reviewed_by="reviewer-3",
        reviewed_at=reviewed_at(),
    ))
    result = engine.verify_sources("CZ", "1/2026")
    assert result["source_records_checked"] == 3
    assert result["source_integrity_verified"] is True
    assert result["deadline_calculation_verified"] is False


def test_empty_source_verification_does_not_claim_success(tmp_path):
    _, _, engine = setup(tmp_path)
    result = engine.verify_sources("CZ", "1/2026")
    assert result["source_integrity_verified"] is False
    assert result["legal_effect_verified"] is False


def test_rejects_event_for_unknown_determination(tmp_path):
    _, source, engine = setup(tmp_path)
    with pytest.raises(LookupError, match="determination"):
        engine.add_event(DeadlineEvent(
            determination_id="missing-determination",
            event_type="suspension",
            event_date="2026-03-20",
            resulting_due_date=None,
            explanation="Suspension recorded from source.",
            source_archive_id=source["archive_id"],
            source_excerpt="The period is suspended.",
            reviewed_by="reviewer-3",
            reviewed_at=reviewed_at(),
        ))
