from __future__ import annotations

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_consolidation import LegalConsolidationEngine, ProvisionSnapshot


def setup_engine(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    doc = RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-esbirka", external_document_id="act-1",
        source_url="https://example.gov.cz/act-1", rights_status="permitted",
    )
    evidence = archive.archive(doc, b"archived source document")
    return archive, evidence, LegalConsolidationEngine(archive, ":memory:")


def snapshot(evidence, provision="§1", start="2020-01-01", end=None, text="Původní znění"):
    return ProvisionSnapshot(
        jurisdiction_id="CZ", act_id="1/1993", provision_id=provision,
        text=text, effective_from=start, effective_until=end,
        source_archive_id=evidence["archive_id"], source_excerpt="doložený úryvek",
        extraction_method="manual_review", reviewed_by="reviewer-1",
        reviewed_at="2026-12-19T10:00:00+01:00",
    )


def test_assemble_active_provisions_for_date(tmp_path):
    _, evidence, engine = setup_engine(tmp_path)
    engine.add_snapshot(snapshot(evidence))
    result = engine.consolidate("CZ", "1/1993", "2024-06-01")
    assert result["provision_count"] == 1
    assert result["provisions"][0]["text"] == "Původní znění"
    assert result["full_act_completeness_verified"] is False


def test_select_newer_snapshot_on_later_date(tmp_path):
    _, evidence, engine = setup_engine(tmp_path)
    engine.add_snapshot(snapshot(evidence, start="2020-01-01", end="2024-01-01"))
    engine.add_snapshot(snapshot(evidence, start="2024-01-01", text="Nové znění"))
    assert engine.consolidate("CZ", "1/1993", "2023-12-31")["provisions"][0]["text"] == "Původní znění"
    assert engine.consolidate("CZ", "1/1993", "2024-01-01")["provisions"][0]["text"] == "Nové znění"


def test_overlapping_provision_intervals_rejected(tmp_path):
    _, evidence, engine = setup_engine(tmp_path)
    engine.add_snapshot(snapshot(evidence))
    with pytest.raises(ValueError, match="overlaps"):
        engine.add_snapshot(snapshot(evidence, start="2023-01-01", text="Konfliktní znění"))


def test_unpermitted_archive_rejected(tmp_path):
    archive, _, engine = setup_engine(tmp_path)
    restricted = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="cz-esbirka", external_document_id="restricted",
        source_url="https://example.gov.cz/restricted", rights_status="restricted",
    ), b"restricted")
    with pytest.raises(PermissionError, match="permitted"):
        engine.add_snapshot(snapshot(restricted))


def test_wrong_jurisdiction_rejected(tmp_path):
    archive, _, engine = setup_engine(tmp_path)
    sk = archive.archive(RawLegalDocument(
        jurisdiction_id="SK", source_id="sk-source", external_document_id="sk-1",
        source_url="https://example.sk/1", rights_status="permitted",
    ), b"slovak evidence")
    with pytest.raises(ValueError, match="jurisdiction"):
        engine.add_snapshot(snapshot(sk))


def test_missing_archive_rejected(tmp_path):
    _, evidence, engine = setup_engine(tmp_path)
    missing = snapshot(evidence)
    missing = ProvisionSnapshot(**{**missing.__dict__, "source_archive_id": "missing"})
    with pytest.raises(LookupError, match="does not exist"):
        engine.add_snapshot(missing)


def test_invalid_date_rejected(tmp_path):
    _, evidence, engine = setup_engine(tmp_path)
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        engine.add_snapshot(snapshot(evidence, start="01.01.2020"))


def test_output_never_claims_legal_certification(tmp_path):
    _, evidence, engine = setup_engine(tmp_path)
    engine.add_snapshot(snapshot(evidence))
    result = engine.consolidate("CZ", "1/1993", "2025-01-01")
    assert result["legal_effect_certified"] is False
    assert engine.consolidation_status()["full_act_completeness_verified"] is False
