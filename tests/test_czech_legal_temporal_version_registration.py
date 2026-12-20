import pytest

from worldcore.czech_legal_artifact_verification import (
    CzechLegalArtifactReview,
    CzechLegalArtifactVerifier,
)
from worldcore.czech_legal_temporal_version_registration import (
    CzechLegalTemporalRegistration,
    CzechLegalTemporalRegistrationError,
    CzechLegalTemporalVersionRegistrar,
)
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_temporal_version import LegalTemporalVersionEngine, LegalTextVersion


def setup(tmp_path, *, rights="permitted", classification="promulgated_binding_pdf"):
    db = tmp_path / "shared.sqlite"
    archive = LegalRawArchive(tmp_path / "objects", str(db))
    payload = b"%PDF-1.7\nminimal-fixture"
    record = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ",
            source_id="CZ-ESBIRKA-REST",
            external_document_id="89/2012-binding.pdf",
            source_url="https://e-sbirka.gov.cz/sb/2012/89",
            rights_status=rights,
            media_type="application/pdf",
        ),
        payload,
    )
    verifier = CzechLegalArtifactVerifier(archive, db)
    verifier.review(CzechLegalArtifactReview(
        archive_id=record["archive_id"],
        classification=classification,
        official_identifier="89/2012-Sb",
        reviewed_by="reviewer-01",
        reviewed_at="2026-12-20T10:00:00+01:00",
        evidence_url="https://e-sbirka.gov.cz/sb/2012/89",
        evidence_excerpt="Human reviewer checked the official promulgated PDF download.",
        reviewer_attested_official_origin=True,
    ))
    engine = LegalTemporalVersionEngine(archive, db)
    registrar = CzechLegalTemporalVersionRegistrar(archive, verifier, engine)
    version = LegalTextVersion(
        jurisdiction_id="CZ",
        act_id="sb/2012/89",
        version_id="promulgated-2012",
        scope_id="ACT",
        archive_id=record["archive_id"],
        published_on="2012-03-22",
        effective_from="2014-01-01",
        kind="enactment",
    )
    registration = CzechLegalTemporalRegistration(version, "89/2012-Sb")
    return registrar, engine, registration


def test_registration_passes_only_with_reviewed_binding_pdf_and_permitted_rights(tmp_path):
    registrar, engine, registration = setup(tmp_path)
    result = registrar.register(registration)
    assert result["registration_gate"] == "passed_source_classification_and_rights_checks"
    assert result["legal_content_verified"] is False
    assert result["legal_validity_verified"] is False
    assert engine.get_version("CZ", "sb/2012/89", "promulgated-2012") is not None


def test_registration_rejects_missing_review(tmp_path):
    registrar, _, registration = setup(tmp_path)
    registrar.artifact_verifier  # verifier exists, but remove no review is tested via fresh archive below
    archive = registrar.archive
    record = archive.get(registration.version.archive_id)
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    engine = LegalTemporalVersionEngine(archive, ":memory:")
    gated = CzechLegalTemporalVersionRegistrar(archive, verifier, engine)
    with pytest.raises(CzechLegalTemporalRegistrationError, match="no human-reviewed"):
        gated.register(registration)


def test_registration_rejects_informative_representation(tmp_path):
    registrar, _, registration = setup(tmp_path)
    review = registrar.artifact_verifier.get_review(registration.version.archive_id)
    # A separately reviewed informative archive cannot pass the binding-PDF gate.
    archive = registrar.archive
    informative = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ",
            source_id="CZ-ESBIRKA-REST",
            external_document_id="89/2012-informative.pdf",
            source_url="https://e-sbirka.gov.cz/sb/2012/89/2014-01-01.PDF",
            rights_status="permitted",
            media_type="application/pdf",
            notes="representation=informative_not_binding",
        ),
        b"%PDF-1.7\ninformative-fixture",
    )
    registrar.artifact_verifier.review(CzechLegalArtifactReview(
        archive_id=informative["archive_id"],
        classification="informative_representation",
        official_identifier="89/2012-Sb",
        reviewed_by="reviewer-01",
        reviewed_at="2026-12-20T10:01:00+01:00",
        evidence_url="https://e-sbirka.gov.cz/sb/2012/89",
        evidence_excerpt="Stable URL representation is informative.",
        reviewer_attested_official_origin=True,
    ))
    version = LegalTextVersion(
        jurisdiction_id="CZ", act_id="sb/2012/89", version_id="info",
        scope_id="ACT", archive_id=informative["archive_id"],
        published_on="2012-03-22", effective_from="2014-01-01",
    )
    with pytest.raises(CzechLegalTemporalRegistrationError, match="requires promulgated_binding_pdf"):
        registrar.register(CzechLegalTemporalRegistration(version, "89/2012-Sb"))


def test_registration_rejects_unknown_rights(tmp_path):
    registrar, _, registration = setup(tmp_path, rights="unknown")
    with pytest.raises(CzechLegalTemporalRegistrationError, match="rights_status=permitted"):
        registrar.register(registration)


def test_registration_rejects_identifier_mismatch(tmp_path):
    registrar, _, registration = setup(tmp_path)
    with pytest.raises(CzechLegalTemporalRegistrationError, match="does not match"):
        registrar.register(CzechLegalTemporalRegistration(
            registration.version, "31/2024-Sb"
        ))


def test_registration_rejects_non_czech_version(tmp_path):
    registrar, _, registration = setup(tmp_path)
    version = LegalTextVersion(
        jurisdiction_id="SK", act_id="sb/2012/89", version_id="sk",
        scope_id="ACT", archive_id=registration.version.archive_id,
        published_on="2012-03-22", effective_from="2014-01-01",
    )
    with pytest.raises(CzechLegalTemporalRegistrationError, match="only Czech"):
        registrar.register(CzechLegalTemporalRegistration(version, "89/2012-Sb"))
