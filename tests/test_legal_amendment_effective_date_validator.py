from __future__ import annotations

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_temporal_version import (
    AmendmentRelation, LegalTemporalVersionEngine, LegalTextVersion,
)
from worldcore.legal_amendment_effective_date_validator import (
    LegalAmendmentEffectiveDateValidator,
)


def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "objects", ":memory:")
    engine = LegalTemporalVersionEngine(archive, ":memory:")
    def source(name):
        return archive.archive(RawLegalDocument(
            jurisdiction_id="CZ", source_id="official",
            external_document_id=name, source_url=f"https://example.gov.cz/{name}",
            rights_status="permitted",
        ), name.encode())
    amendment_source = source("amendment")
    version_source = source("version")
    return engine, amendment_source, version_source


def add_relation(engine, evidence, *, published="2020-01-01",
                 effective="2020-02-01", target_version="v2", scope="§1"):
    return engine.add_amendment_relation(AmendmentRelation(
        jurisdiction_id="CZ", amending_act_id="2/2020",
        amended_act_id="1/1993", relation_type="amends",
        published_on=published, effective_from=effective,
        source_archive_id=evidence["archive_id"], target_scope_id=scope,
        target_version_id=target_version, provision_reference="§1",
    ))


def add_version(engine, evidence, *, version_id="v2",
                start="2020-02-01", scope="§1"):
    return engine.add_version(LegalTextVersion(
        jurisdiction_id="CZ", act_id="1/1993", version_id=version_id,
        scope_id=scope, archive_id=evidence["archive_id"],
        published_on="2020-01-01", effective_from=start,
        kind="amendment", amendment_act_id="2/2020",
    ))


def test_matching_amendment_and_version_dates_pass(tmp_path):
    engine, amendment, version = setup(tmp_path)
    add_relation(engine, amendment)
    add_version(engine, version)
    result = LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
    assert result["finding_count"] == 0
    assert result["status"] == "no_metadata_conflicts_detected"
    assert result["legal_effect_verified"] is False


def test_missing_version_start_is_flagged(tmp_path):
    engine, amendment, version = setup(tmp_path)
    add_relation(engine, amendment)
    add_version(engine, version, start="2020-03-01")
    result = LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
    assert "NO_VERSION_STARTS_ON_AMENDMENT_DATE" in {
        item["code"] for item in result["findings"]
    }


def test_publication_after_effective_date_is_flagged(tmp_path):
    engine, amendment, _ = setup(tmp_path)
    add_relation(engine, amendment, published="2020-03-01", effective="2020-02-01")
    result = LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
    assert "EFFECTIVE_BEFORE_PUBLICATION" in {
        item["code"] for item in result["findings"]
    }


def test_missing_referenced_version_is_flagged(tmp_path):
    engine, amendment, _ = setup(tmp_path)
    add_relation(engine, amendment, target_version="missing")
    result = LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
    assert "TARGET_VERSION_NOT_FOUND" in {item["code"] for item in result["findings"]}


def test_target_version_date_mismatch_is_flagged(tmp_path):
    engine, amendment, version = setup(tmp_path)
    add_relation(engine, amendment)
    add_version(engine, version, start="2020-03-01")
    result = LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
    assert "TARGET_VERSION_DATE_MISMATCH" in {
        item["code"] for item in result["findings"]
    }


def test_audit_is_scoped_to_jurisdiction_and_act(tmp_path):
    engine, amendment, version = setup(tmp_path)
    add_relation(engine, amendment)
    add_version(engine, version)
    result = LegalAmendmentEffectiveDateValidator(engine).audit("SK", "1/1993")
    assert result["relations_checked"] == 0
    assert result["finding_count"] == 0


def test_invalid_audit_arguments_rejected(tmp_path):
    engine, _, _ = setup(tmp_path)
    validator = LegalAmendmentEffectiveDateValidator(engine)
    with pytest.raises(ValueError, match="jurisdiction_id"):
        validator.audit("", "1/1993")
    with pytest.raises(ValueError, match="amended_act_id"):
        validator.audit("CZ", "")


def test_empty_timeline_is_not_claimed_complete(tmp_path):
    engine, _, _ = setup(tmp_path)
    result = LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
    assert result["status"] == "no_metadata_conflicts_detected"
    assert result["temporal_completeness_verified"] is False
    assert result["source_authenticity_verified"] is False


def test_invalid_stored_date_is_rejected(tmp_path):
    engine, amendment, _ = setup(tmp_path)
    add_relation(engine, amendment)
    # Tampering simulation verifies defensive parsing of persisted metadata.
    with engine._connect() as db:
        db.execute(
            "UPDATE legal_amendment_relations SET published_on='01.01.2020'"
        )
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        LegalAmendmentEffectiveDateValidator(engine).audit("CZ", "1/1993")
