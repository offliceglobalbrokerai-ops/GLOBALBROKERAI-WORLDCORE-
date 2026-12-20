from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_provision_change_coverage import (
    CzechLegalProvisionChangeCoverageAuditor,
    CzechLegalProvisionCoverageAuditError,
)
from worldcore.legal_consolidation import LegalConsolidationEngine, ProvisionSnapshot
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


@pytest.fixture
def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "raw", tmp_path / "db.sqlite")
    engine = LegalConsolidationEngine(archive, tmp_path / "db.sqlite")
    auditor = CzechLegalProvisionChangeCoverageAuditor(archive, engine)
    return archive, engine, auditor


def add_snapshot(setup, provision="§ 1", start="2020-01-01", end=None, text="Původní text"):
    archive, engine, _ = setup
    payload = ("official source " + provision + start).encode()
    doc = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="CZ-ESBIRKA",
        external_document_id="act-1-" + provision + "-" + start,
        source_url="https://e-sbirka.gov.cz/sb/2020/1",
        rights_status="permitted", media_type="application/pdf",
    ), payload)
    return engine.add_snapshot(ProvisionSnapshot(
        jurisdiction_id="CZ", act_id="1/2020", provision_id=provision,
        text=text, effective_from=start, effective_until=end,
        source_archive_id=doc["archive_id"], source_excerpt="Relevant source excerpt",
        extraction_method="human-reviewed-text-extraction",
        reviewed_by="reviewer-1", reviewed_at=datetime.now(timezone.utc).isoformat(),
    ))


def expected(row, verified=True):
    return {
        "provision_id": row["provision_id"],
        "effective_from": row["effective_from"],
        "effective_until": row["effective_until"],
        "text_sha256": row["text_sha256"],
        "source_sha256": row["source_sha256"],
        "source_archive_id": row["source_archive_id"],
        "metadata_verified": verified,
    }


def test_exact_provision_snapshot_match(setup):
    row = add_snapshot(setup)
    report = setup[2].audit(
        act_id="1/2020", expected_snapshots=[expected(row)],
        source_snapshot_id="inventory-1", source_snapshot_verified=True,
    )
    assert report["error_count"] == 0
    assert report["warning_count"] == 0
    assert report["provision_metadata_complete_against_inventory"] is True
    assert report["full_act_completeness_verified"] is False


def test_missing_snapshot_is_error(setup):
    item = {
        "provision_id": "§ 1",
        "effective_from": "2020-01-01",
        "effective_until": None,
        "text_sha256": hashlib.sha256(b"Expected text").hexdigest(),
        "metadata_verified": True,
    }
    report = setup[2].audit(
        act_id="1/2020", expected_snapshots=[item],
        source_snapshot_id="inventory-1", source_snapshot_verified=True,
    )
    assert any(item["code"] == "PROVISION_VERSION_MISSING" for item in report["findings"])


def test_text_hash_mismatch_is_error(setup):
    row = add_snapshot(setup)
    item = expected(row)
    item["text_sha256"] = hashlib.sha256(b"different").hexdigest()
    report = setup[2].audit(
        act_id="1/2020", expected_snapshots=[item],
        source_snapshot_id="inventory-1", source_snapshot_verified=True,
    )
    assert any(item["code"] == "PROVISION_TEXT_HASH_MISMATCH" for item in report["findings"])


def test_interval_gap_is_reported(setup):
    first = add_snapshot(setup, start="2020-01-01", end="2021-01-01")
    second = add_snapshot(setup, start="2021-03-01", end=None, text="Nové znění")
    report = setup[2].audit(
        act_id="1/2020", expected_snapshots=[expected(first), expected(second)],
        source_snapshot_id="inventory-1", source_snapshot_verified=True,
    )
    assert any(item["code"] == "EXPECTED_PROVISION_TIMELINE_GAP" for item in report["findings"])


def test_unreviewed_metadata_is_warning(setup):
    row = add_snapshot(setup)
    report = setup[2].audit(
        act_id="1/2020", expected_snapshots=[expected(row, verified=False)],
        source_snapshot_id="inventory-1", source_snapshot_verified=True,
    )
    assert any(item["code"] == "EXPECTED_PROVISION_METADATA_UNVERIFIED" for item in report["findings"])


def test_extra_local_snapshot_is_warning(setup):
    add_snapshot(setup)
    report = setup[2].audit(
        act_id="1/2020", expected_snapshots=[],
        source_snapshot_id="inventory-1", source_snapshot_verified=True,
    )
    assert any(item["code"] == "LOCAL_PROVISION_VERSION_NOT_IN_INVENTORY" for item in report["findings"])


def test_duplicate_expected_key_rejected(setup):
    row = add_snapshot(setup)
    with pytest.raises(CzechLegalProvisionCoverageAuditError):
        setup[2].audit(
            act_id="1/2020", expected_snapshots=[expected(row), expected(row)],
            source_snapshot_id="inventory-1",
        )


def test_invalid_hash_rejected(setup):
    row = add_snapshot(setup)
    item = expected(row)
    item["text_sha256"] = "not-a-hash"
    with pytest.raises(CzechLegalProvisionCoverageAuditError):
        setup[2].audit(
            act_id="1/2020", expected_snapshots=[item],
            source_snapshot_id="inventory-1",
        )
