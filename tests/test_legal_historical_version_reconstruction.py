from __future__ import annotations

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_temporal_version import LegalTemporalVersionEngine, LegalTextVersion
from worldcore.legal_historical_version_reconstruction import (
    LegalHistoricalVersionReconstruction,
)


def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    engine = LegalTemporalVersionEngine(archive, ":memory:")
    def source(name, jurisdiction="CZ", rights="permitted"):
        return archive.archive(RawLegalDocument(
            jurisdiction_id=jurisdiction, source_id="official",
            external_document_id=name, source_url=f"https://example.gov.cz/{name}",
            rights_status=rights,
        ), (name + " source bytes").encode())
    def version(name, start, end=None, *, jurisdiction="CZ", rights="permitted",
                published="2020-01-01", scope="ACT"):
        record = source(name, jurisdiction, rights)
        return engine.add_version(LegalTextVersion(
            jurisdiction_id=jurisdiction, act_id="1/1993",
            version_id=name, scope_id=scope, archive_id=record["archive_id"],
            published_on=published, effective_from=start, effective_until=end,
            kind="enactment",
        ))
    return archive, engine, source, version


def test_builds_ordered_timeline_and_verifies_source_bytes(tmp_path):
    archive, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01", "2021-01-01")
    add("v2", "2021-01-01")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert [item["version_id"] for item in result["timeline"]] == ["v1", "v2"]
    assert result["source_bytes_integrity_verified"] is True
    assert result["historical_text_reconstructed"] is False


def test_flags_gap_between_recorded_intervals(tmp_path):
    _, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01", "2021-01-01")
    add("v2", "2021-03-01")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert "UNRECORDED_INTERVAL_GAP" in {item["code"] for item in result["findings"]}


def test_flags_effective_date_before_publication(tmp_path):
    _, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01", published="2020-02-01")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert "EFFECTIVE_BEFORE_PUBLICATION" in {item["code"] for item in result["findings"]}


def test_empty_timeline_does_not_claim_completeness(tmp_path):
    _, engine, _, _ = setup(tmp_path)
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert result["timeline_status"] == "no_versions_recorded"
    assert result["temporal_completeness_verified"] is False
    assert result["source_bytes_integrity_verified"] is False


def test_rejects_missing_identifiers(tmp_path):
    _, engine, _, _ = setup(tmp_path)
    recon = LegalHistoricalVersionReconstruction(engine)
    with pytest.raises(ValueError, match="jurisdiction_id"):
        recon.build_timeline("", "1/1993")
    with pytest.raises(ValueError, match="act_id"):
        recon.build_timeline("CZ", "")


def test_separates_jurisdictions_and_scopes(tmp_path):
    _, engine, _, add = setup(tmp_path)
    add("cz", "2020-01-01")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("SK", "1/1993")
    assert result["version_count"] == 0


def test_records_amendment_relation_linkage(tmp_path):
    archive, engine, source, add = setup(tmp_path)
    add("v1", "2020-01-01", "2021-01-01")
    record = source("amendment")
    from worldcore.legal_temporal_version import AmendmentRelation
    relation = engine.add_amendment_relation(AmendmentRelation(
        jurisdiction_id="CZ", amending_act_id="2/2021",
        amended_act_id="1/1993", relation_type="amends",
        published_on="2020-12-01", effective_from="2021-01-01",
        source_archive_id=record["archive_id"], target_scope_id="ACT",
        target_version_id="v2",
    ))
    add("v2", "2021-01-01")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert relation["relation_id"] in result["timeline"][1]["matching_amendment_relation_ids"]


def test_non_permitted_source_is_flagged(tmp_path):
    _, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01", rights="restricted")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert "ARCHIVE_RIGHTS_NOT_PERMITTED" in {item["code"] for item in result["findings"]}
    assert result["source_bytes_integrity_verified"] is False


def test_archive_tampering_is_detected(tmp_path):
    archive, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01")
    version = engine.list_versions("CZ", "1/1993")[0]
    record = archive.get(version["archive_id"])
    path = archive._object_path(record["content_sha256"])
    path.write_bytes(b"tampered bytes")
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert "ARCHIVE_READ_OR_INTEGRITY_FAILURE" in {
        item["code"] for item in result["findings"]
    }
    assert result["source_bytes_integrity_verified"] is False


def test_open_ended_prior_version_is_flagged_if_later_version_exists(tmp_path):
    _, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01")
    # Temporal engine correctly rejects overlap; simulate legacy/corrupt database state.
    with engine._connect() as db:
        db.execute(
            "UPDATE legal_text_versions SET effective_until='2020-12-31' "
            "WHERE version_id='v1'"
        )
    add("v2", "2021-01-01")
    with engine._connect() as db:
        db.execute(
            "UPDATE legal_text_versions SET effective_until=NULL WHERE version_id='v1'"
        )
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert "OPEN_ENDED_VERSION_BEFORE_LATER_VERSION" in {
        item["code"] for item in result["findings"]
    }



def test_flags_overlapping_intervals_in_corrupt_legacy_data(tmp_path):
    _, engine, _, add = setup(tmp_path)
    add("v1", "2020-01-01", "2021-01-01")
    add("v2", "2021-01-01")
    with engine._connect() as db:
        db.execute(
            "UPDATE legal_text_versions SET effective_until='2021-06-01' "
            "WHERE version_id='v1'"
        )
    result = LegalHistoricalVersionReconstruction(engine).build_timeline("CZ", "1/1993")
    assert "OVERLAPPING_VERSION_INTERVALS" in {
        item["code"] for item in result["findings"]
    }
