from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_artifact_verification import (
    CzechLegalArtifactReview,
    CzechLegalArtifactVerificationError,
    CzechLegalArtifactVerifier,
)
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


def make_archive(tmp_path, payload=b"%PDF-1.7\nfixture"):
    archive = LegalRawArchive(
        storage_root=tmp_path / "objects",
        database_path=str(tmp_path / "archive.sqlite"),
    )
    record = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ",
            source_id="CZ-ESBIRKA-REST",
            external_document_id="89/2012",
            source_url="https://e-sbirka.gov.cz/download/fixture.pdf",
            rights_status="unknown",
            media_type="application/pdf",
        ),
        payload,
    )
    return archive, record


def make_review(record, **changes):
    values = {
        "archive_id": record["archive_id"],
        "classification": "promulgated_binding_pdf",
        "official_identifier": "89/2012-Sb",
        "reviewed_by": "reviewer-01",
        "reviewed_at": "2026-12-20T10:00:00+01:00",
        "evidence_url": "https://e-sbirka.gov.cz/sb/2012/89",
        "evidence_excerpt": "Reviewer inspected the official download dialog and source record.",
        "reviewer_attested_official_origin": True,
    }
    values.update(changes)
    return CzechLegalArtifactReview(**values)


def test_human_review_records_binding_pdf_without_legal_certification(tmp_path):
    archive, record = make_archive(tmp_path)
    verifier = CzechLegalArtifactVerifier(archive, tmp_path / "reviews.sqlite")
    result = verifier.review(make_review(record))
    assert result["classification"] == "promulgated_binding_pdf"
    assert result["content_sha256"] == record["content_sha256"]
    assert result["legal_content_verified"] is False
    assert result["legal_validity_verified"] is False
    assert verifier.get_review(record["archive_id"])["review_id"] == result["review_id"]


def test_review_is_idempotent_for_identical_evidence(tmp_path):
    archive, record = make_archive(tmp_path)
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    review = make_review(record)
    assert verifier.review(review) == verifier.review(review)


def test_conflicting_second_review_is_rejected(tmp_path):
    archive, record = make_archive(tmp_path)
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    verifier.review(make_review(record))
    with pytest.raises(CzechLegalArtifactVerificationError, match="immutable review"):
        verifier.review(make_review(record, classification="other"))


def test_binding_classification_requires_pdf_signature_and_mime(tmp_path):
    archive, record = make_archive(tmp_path, payload=b"not a pdf")
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    with pytest.raises(CzechLegalArtifactVerificationError, match="verified PDF bytes"):
        verifier.review(make_review(record))


def test_reviewer_attestation_is_mandatory(tmp_path):
    archive, record = make_archive(tmp_path)
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    with pytest.raises(CzechLegalArtifactVerificationError, match="attest"):
        verifier.review(make_review(record, reviewer_attested_official_origin=False))


def test_non_official_evidence_domain_is_rejected(tmp_path):
    archive, record = make_archive(tmp_path)
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    with pytest.raises(CzechLegalArtifactVerificationError, match="official e-Sbírka"):
        verifier.review(make_review(record, evidence_url="https://example.com/evidence"))


def test_wrong_jurisdiction_is_rejected(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", str(tmp_path / "archive.sqlite"))
    record = archive.archive(
        RawLegalDocument(
            jurisdiction_id="SK",
            source_id="source",
            external_document_id="x",
            source_url="https://e-sbirka.gov.cz/x",
            media_type="application/pdf",
        ),
        b"%PDF-1.7\nfixture",
    )
    verifier = CzechLegalArtifactVerifier(archive, ":memory:")
    with pytest.raises(CzechLegalArtifactVerificationError, match="only Czech"):
        verifier.review(make_review(record))
