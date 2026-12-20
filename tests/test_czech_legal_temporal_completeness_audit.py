from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_artifact_verification import (
    CzechLegalArtifactReview, CzechLegalArtifactVerifier,
)
from worldcore.czech_legal_temporal_completeness_audit import (
    CzechLegalTemporalAuditError, CzechLegalTemporalCompletenessAuditor,
)
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_temporal_version import LegalTemporalVersionEngine, LegalTextVersion


@pytest.fixture
def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "raw", tmp_path / "db.sqlite")
    verifier = CzechLegalArtifactVerifier(archive, tmp_path / "db.sqlite")
    engine = LegalTemporalVersionEngine(archive, tmp_path / "db.sqlite")
    auditor = CzechLegalTemporalCompletenessAuditor(archive, verifier, engine)
    return archive, verifier, engine, auditor


def add_version(setup, version_id="v1", start="2020-01-01", end="2022-01-01"):
    archive, verifier, engine, _ = setup
    payload = b"%PDF-1.7\nfixture"
    doc = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="CZ-ESBIRKA-REST",
        external_document_id=f"law-{version_id}", source_url="https://e-sbirka.gov.cz/sb/2020/1",
        rights_status="permitted", media_type="application/pdf",
    ), payload)
    verifier.review(CzechLegalArtifactReview(
        archive_id=doc["archive_id"], classification="promulgated_binding_pdf",
        official_identifier="1/2020", reviewed_by="reviewer-1",
        reviewed_at=datetime.now(timezone.utc).isoformat(),
        evidence_url="https://e-sbirka.gov.cz/sb/2020/1",
        evidence_excerpt="Ověřený údaj o vyhlášeném dokumentu.",
        reviewer_attested_official_origin=True,
    ))
    engine.add_version(LegalTextVersion(
        jurisdiction_id="CZ", act_id="1/2020", version_id=version_id,
        scope_id="ACT", archive_id=doc["archive_id"], published_on="2020-01-01",
        effective_from=start, effective_until=end, kind="enactment",
        source_reference="https://e-sbirka.gov.cz/sb/2020/1",
    ))


def expected(version_id="v1", start="2020-01-01", end="2022-01-01"):
    return {
        "version_id": version_id, "effective_from": start, "effective_until": end,
        "published_on": "2020-01-01",
        "source_reference": "https://e-sbirka.gov.cz/sb/2020/1",
        "metadata_verified": True,
    }


def test_exact_match_passes_against_snapshot_but_not_legal_certification(setup):
    add_version(setup)
    report = setup[3].audit(
        act_id="1/2020", expected_versions=[expected()],
        source_snapshot_id="snapshot-1", source_snapshot_verified=True,
    )
    assert report["error_count"] == 0
    assert report["warning_count"] == 0
    assert report["timeline_metadata_complete_against_snapshot"] is True
    assert report["legal_database_complete"] is False
    assert report["legal_validity_verified"] is False


def test_missing_expected_version_is_error(setup):
    report = setup[3].audit(
        act_id="1/2020", expected_versions=[expected()],
        source_snapshot_id="snapshot-1", source_snapshot_verified=True,
    )
    assert report["missing_version_ids"] == ["v1"]
    assert report["error_count"] == 1


def test_future_version_is_included_and_interval_checked(setup):
    add_version(setup, "future", "2030-01-01", None)
    report = setup[3].audit(
        act_id="1/2020",
        expected_versions=[expected("future", "2030-01-01", None)],
        source_snapshot_id="snapshot-1", source_snapshot_verified=True,
    )
    assert report["matched_version_count"] == 1
    assert report["error_count"] == 0


def test_gap_in_expected_timeline_is_reported(setup):
    report = setup[3].audit(
        act_id="1/2020",
        expected_versions=[
            expected("a", "2020-01-01", "2021-01-01"),
            expected("b", "2021-03-01", None),
        ],
        source_snapshot_id="snapshot-1", source_snapshot_verified=True,
    )
    assert any(i["code"] == "EXPECTED_INTERVAL_GAP" for i in report["issues"])


def test_overlapping_expected_timeline_is_error(setup):
    report = setup[3].audit(
        act_id="1/2020",
        expected_versions=[
            expected("a", "2020-01-01", "2022-01-01"),
            expected("b", "2021-01-01", None),
        ],
        source_snapshot_id="snapshot-1", source_snapshot_verified=True,
    )
    assert any(i["code"] == "EXPECTED_INTERVAL_OVERLAP" for i in report["issues"])


def test_unverified_source_snapshot_is_warning(setup):
    report = setup[3].audit(
        act_id="1/2020", expected_versions=[],
        source_snapshot_id="snapshot-1", source_snapshot_verified=False,
    )
    assert report["warning_count"] == 1


def test_duplicate_expected_ids_rejected(setup):
    with pytest.raises(CzechLegalTemporalAuditError):
        setup[3].audit(
            act_id="1/2020", expected_versions=[expected(), expected()],
            source_snapshot_id="snapshot-1",
        )


def test_local_extra_version_is_reported(setup):
    add_version(setup)
    report = setup[3].audit(
        act_id="1/2020", expected_versions=[],
        source_snapshot_id="snapshot-1", source_snapshot_verified=True,
    )
    assert report["extra_local_version_ids"] == ["v1"]
    assert any(i["code"] == "LOCAL_VERSION_NOT_IN_SOURCE_SNAPSHOT" for i in report["issues"])
