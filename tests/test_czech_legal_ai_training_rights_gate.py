from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_source_snapshot_manifest import CzechLegalSourceSnapshotManifest
from worldcore.czech_legal_ai_training_rights_gate import (
    CzechLegalAITrainingRightsGate,
    CzechLegalAITrainingRightsGateError,
)
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


def _setup(tmp_path, *, policy_verifier=lambda manifest, purpose: True,
           ai_status="permitted", commercial="permitted", redistribution="permitted"):
    archive = LegalRawArchive(
        storage_root=tmp_path / "objects",
        database_path=str(tmp_path / "archive.sqlite"),
    )
    raw = b'{"law":"fixture","version":1}'
    record = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ", source_id="CZ-SOURCE",
            external_document_id="/sb/2026/42",
            source_url="https://e-sbirka.gov.cz/sb/2026/42",
            rights_status="permitted", media_type="application/json",
        ), raw,
    )
    manifests = CzechLegalSourceSnapshotManifest(
        archive, database_path=str(tmp_path / "manifest.sqlite")
    )
    manifest = manifests.create(
        archive_id=record["archive_id"],
        retrieved_at=datetime.now(timezone.utc).isoformat(),
        artifact_kind="official_artifact", artifact_id="CZ:SB:2026:42",
        rights_status="permitted", rights_basis="Reviewed licence and TDM assessment",
        rights_assessed_by="rights-reviewer", rights_assessed_at=datetime.now(timezone.utc).isoformat(),
        commercial_use_status=commercial, ai_training_use_status=ai_status,
        redistribution_status=redistribution,
    )
    gate = CzechLegalAITrainingRightsGate(
        manifests, policy_verifier, database_path=str(tmp_path / "gate.sqlite")
    )
    return manifest, gate


def test_explicit_rights_and_policy_verification_are_required(tmp_path):
    manifest, gate = _setup(tmp_path)
    result = gate.evaluate(manifest["manifest_id"])
    assert result["decision"] == "eligible"
    assert result["reason_codes"] == []
    assert result["manifest_integrity_status"] == "verified"


def test_unknown_ai_training_rights_are_rejected(tmp_path):
    manifest, gate = _setup(tmp_path, ai_status="unknown")
    result = gate.evaluate(manifest["manifest_id"])
    assert result["decision"] == "rejected"
    assert "AI_TRAINING_PERMISSION_NOT_EXPLICITLY_PERMITTED" in result["reason_codes"]


def test_commercial_training_requires_commercial_permission(tmp_path):
    manifest, gate = _setup(tmp_path, commercial="restricted")
    result = gate.evaluate(manifest["manifest_id"])
    assert "COMMERCIAL_USE_NOT_EXPLICITLY_PERMITTED" in result["reason_codes"]


def test_external_dataset_distribution_requires_redistribution_permission(tmp_path):
    manifest, gate = _setup(tmp_path, redistribution="unknown")
    result = gate.evaluate(manifest["manifest_id"])
    assert "REDISTRIBUTION_NOT_EXPLICITLY_PERMITTED" in result["reason_codes"]
    allowed = gate.evaluate(manifest["manifest_id"], require_redistribution=False)
    assert allowed["decision"] == "eligible"


def test_missing_policy_verifier_fails_closed(tmp_path):
    manifest, gate = _setup(tmp_path, policy_verifier=None)
    result = gate.evaluate(manifest["manifest_id"])
    assert result["decision"] == "rejected"
    assert "LEGAL_POLICY_VERIFIER_NOT_CONFIGURED" in result["reason_codes"]


def test_policy_verifier_false_or_exception_fails_closed(tmp_path):
    manifest, gate = _setup(tmp_path, policy_verifier=lambda _m, _p: False)
    assert gate.evaluate(manifest["manifest_id"])["decision"] == "rejected"
    _, broken = _setup(tmp_path / "second", policy_verifier=lambda _m, _p: 1 / 0)
    # A separate manifest store ensures the test checks verifier exception handling.
    second_manifest = broken.manifests.list_manifests()[0]
    result = broken.evaluate(second_manifest["manifest_id"])
    assert result["policy_verifier_status"] == "error"
    assert result["decision"] == "rejected"


def test_batch_deduplicates_and_returns_only_eligible_ids(tmp_path):
    manifest, gate = _setup(tmp_path)
    result = gate.evaluate_batch([manifest["manifest_id"], manifest["manifest_id"]])
    assert result["candidate_count"] == 1
    assert result["eligible_manifest_ids"] == [manifest["manifest_id"]]
    assert result["dataset_exported"] is False


def test_batch_limit_and_unknown_manifest(tmp_path):
    manifest, gate = _setup(tmp_path)
    with pytest.raises(ValueError):
        gate.evaluate_batch([manifest["manifest_id"]], max_items=0)
    with pytest.raises(KeyError):
        gate.evaluate("missing-manifest")


def test_decisions_are_persisted_and_queryable(tmp_path):
    manifest, gate = _setup(tmp_path)
    result = gate.evaluate(manifest["manifest_id"])
    assert gate.get_decision(result["decision_id"])["decision"] == "eligible"
    assert gate.list_decisions(manifest_id=manifest["manifest_id"])[0]["decision"] == "eligible"
    assert gate.status()["decision_count"] == 1


def test_noncommercial_research_does_not_skip_training_rights_or_redistribution(tmp_path):
    manifest, gate = _setup(tmp_path, commercial="unknown", redistribution="permitted")
    result = gate.evaluate(manifest["manifest_id"], purpose="noncommercial_research")
    assert result["decision"] == "eligible"
    with pytest.raises(CzechLegalAITrainingRightsGateError):
        gate.evaluate(manifest["manifest_id"], purpose="personal_use")
