from __future__ import annotations

import pytest

from worldcore.czech_legal_amendment_coverage_audit import (
    CzechLegalAmendmentAuditError, CzechLegalAmendmentCoverageAuditor,
)
from worldcore.legal_amendment_graph import AmendmentEdge, LegalAmendmentGraph
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.legal_transitional_provisions import LegalTransitionalProvisionEngine


@pytest.fixture
def setup(tmp_path):
    archive = LegalRawArchive(tmp_path / "raw", tmp_path / "db.sqlite")
    graph = LegalAmendmentGraph(archive, tmp_path / "db.sqlite")
    transitions = LegalTransitionalProvisionEngine(archive, tmp_path / "db.sqlite")
    auditor = CzechLegalAmendmentCoverageAuditor(archive, graph, transitions)
    return archive, graph, transitions, auditor


def add_edge(setup, provision="§ 10"):
    archive, graph, _, _ = setup
    doc = archive.archive(RawLegalDocument(
        jurisdiction_id="CZ", source_id="CZ-ESBIRKA",
        external_document_id="amendment-12-2024",
        source_url="https://e-sbirka.gov.cz/sb/2024/12",
        rights_status="permitted", media_type="application/pdf",
    ), b"%PDF-1.7 amendment evidence")
    graph.add_edge(AmendmentEdge(
        jurisdiction_id="CZ", amending_act_id="12/2024",
        amended_act_id="89/2012", relation_type="amends",
        published_on="2024-02-01", effective_from="2024-07-01",
        source_archive_id=doc["archive_id"], provision_reference=provision,
    ))


def expected(provisions=None):
    return {
        "amending_act_id": "12/2024", "amended_act_id": "89/2012",
        "relation_type": "amends", "published_on": "2024-02-01",
        "effective_from": "2024-07-01",
        "provision_references": provisions or ["§ 10"],
        "expected_transition_provision_ids": [],
        "metadata_verified": True,
    }


def test_exact_edge_and_provision_match(setup):
    add_edge(setup)
    report = setup[3].audit(
        target_act_id="89/2012", expected_amendments=[expected()],
        source_snapshot_id="snapshot-2024", source_snapshot_verified=True,
    )
    assert report["error_count"] == 0
    assert report["warning_count"] == 0
    assert report["amendment_metadata_complete_against_snapshot"] is True
    assert report["legal_database_complete"] is False


def test_missing_amendment_edge_is_error(setup):
    report = setup[3].audit(
        target_act_id="89/2012", expected_amendments=[expected()],
        source_snapshot_id="snapshot-2024", source_snapshot_verified=True,
    )
    assert any(x["code"] == "AMENDMENT_EDGE_MISSING" for x in report["findings"])


def test_missing_provision_edge_is_error(setup):
    add_edge(setup, "§ 11")
    report = setup[3].audit(
        target_act_id="89/2012", expected_amendments=[expected(["§ 10", "§ 11"])],
        source_snapshot_id="snapshot-2024", source_snapshot_verified=True,
    )
    assert any(x["code"] == "EXPECTED_PROVISION_REFERENCE_MISSING" for x in report["findings"])


def test_date_mismatch_is_error(setup):
    add_edge(setup)
    item = expected()
    item["effective_from"] = "2024-08-01"
    report = setup[3].audit(
        target_act_id="89/2012", expected_amendments=[item],
        source_snapshot_id="snapshot-2024", source_snapshot_verified=True,
    )
    assert any(x["code"] == "AMENDMENT_DATE_MISMATCH" for x in report["findings"])


def test_unverified_source_snapshot_is_warning(setup):
    report = setup[3].audit(
        target_act_id="89/2012", expected_amendments=[],
        source_snapshot_id="snapshot-2024", source_snapshot_verified=False,
    )
    assert report["warning_count"] == 1


def test_unexpected_local_edge_is_warning(setup):
    add_edge(setup)
    report = setup[3].audit(
        target_act_id="89/2012", expected_amendments=[],
        source_snapshot_id="snapshot-2024", source_snapshot_verified=True,
    )
    assert any(x["code"] == "LOCAL_AMENDMENT_NOT_IN_SOURCE_SNAPSHOT" for x in report["findings"])


def test_wrong_target_rejected(setup):
    item = expected()
    item["amended_act_id"] = "1/2000"
    with pytest.raises(CzechLegalAmendmentAuditError):
        setup[3].audit(
            target_act_id="89/2012", expected_amendments=[item],
            source_snapshot_id="snapshot-2024",
        )


def test_duplicate_expected_relation_rejected(setup):
    with pytest.raises(CzechLegalAmendmentAuditError):
        setup[3].audit(
            target_act_id="89/2012", expected_amendments=[expected(), expected()],
            source_snapshot_id="snapshot-2024",
        )
