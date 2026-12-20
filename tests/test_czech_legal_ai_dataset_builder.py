"""Offline tests for Czech legal AI dataset candidate manifests."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument
from worldcore.czech_legal_source_snapshot_manifest import CzechLegalSourceSnapshotManifest
from worldcore.czech_legal_ai_training_rights_gate import CzechLegalAITrainingRightsGate
from worldcore.czech_legal_ai_dataset_builder import (
    CzechLegalAIDatasetBuilder,
    CzechLegalAIDatasetBuilderError,
)


def make_stack(tmp_path, *, permitted=True):
    archive = LegalRawArchive(
        storage_root=tmp_path / "raw", database_path=str(tmp_path / "archive.db")
    )
    now = datetime.now(timezone.utc).isoformat()
    raw = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ",
            source_id="fixture-source",
            external_document_id="act-1",
            source_url="https://example.test/act-1",
            rights_status="permitted" if permitted else "unknown",
        ),
        b"synthetic legal fixture; not a real statute",
    )
    manifests = CzechLegalSourceSnapshotManifest(
        archive, database_path=str(tmp_path / "manifests.db")
    )
    manifest = manifests.create(
        archive_id=raw["archive_id"],
        retrieved_at=now,
        artifact_kind="official_artifact",
        artifact_id="fixture-act-1",
        rights_status="permitted" if permitted else "unknown",
        rights_basis="Test-only documented permission" if permitted else None,
        rights_assessed_by="test-reviewer" if permitted else None,
        rights_assessed_at=now if permitted else None,
        commercial_use_status="permitted" if permitted else "unknown",
        ai_training_use_status="permitted" if permitted else "unknown",
        redistribution_status="permitted" if permitted else "unknown",
    )
    gate = CzechLegalAITrainingRightsGate(
        manifests,
        rights_policy_verifier=lambda _manifest, _purpose: {
            "verified": True, "policy_id": "test-policy"
        },
        database_path=str(tmp_path / "rights.db"),
    )
    builder = CzechLegalAIDatasetBuilder(
        manifests, gate, database_path=str(tmp_path / "datasets.db")
    )
    return builder, manifest


def test_builds_candidate_manifest_without_export(tmp_path):
    builder, manifest = make_stack(tmp_path)
    result = builder.build(
        [{"manifest_id": manifest["manifest_id"], "group_key": "act-family-1"}],
        dataset_name="CZ fixture dataset",
    )
    assert result["included_count"] == 1
    assert result["export_enabled"] is False
    assert result["manifest"]["source_bytes_exported"] is False
    assert result["items"][0]["split"] in {"train", "validation", "evaluation"}


def test_unknown_training_rights_are_rejected(tmp_path):
    builder, manifest = make_stack(tmp_path, permitted=False)
    result = builder.build(
        [{"manifest_id": manifest["manifest_id"], "group_key": "act-family-1"}],
        dataset_name="rejected fixture",
    )
    assert result["included_count"] == 0
    assert result["rejected_count"] == 1


def test_same_group_always_uses_same_split(tmp_path):
    builder, manifest = make_stack(tmp_path)
    other = dict(manifest)
    # A second manifest can share a family key; use two independently archived records.
    archive = builder.manifests.archive
    now = datetime.now(timezone.utc).isoformat()
    raw2 = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ", source_id="fixture-source",
            external_document_id="act-1-version-2",
            source_url="https://example.test/act-1-version-2", rights_status="permitted",
        ),
        b"second synthetic version",
    )
    manifest2 = builder.manifests.create(
        archive_id=raw2["archive_id"], retrieved_at=now,
        artifact_kind="official_artifact", artifact_id="fixture-act-1-v2",
        rights_status="permitted", rights_basis="Test-only documented permission",
        rights_assessed_by="test-reviewer", rights_assessed_at=now,
        commercial_use_status="permitted", ai_training_use_status="permitted",
        redistribution_status="permitted",
    )
    result = builder.build([
        {"manifest_id": manifest["manifest_id"], "group_key": "same-act-family"},
        {"manifest_id": manifest2["manifest_id"], "group_key": "same-act-family"},
    ], dataset_name="group split")
    assert len({item["split"] for item in result["items"]}) == 1


def test_deterministic_dataset_id(tmp_path):
    builder, manifest = make_stack(tmp_path)
    candidates = [{"manifest_id": manifest["manifest_id"], "group_key": "family-a"}]
    first = builder.build(candidates, dataset_name="stable")
    second = builder.build(candidates, dataset_name="stable")
    assert first["dataset_id"] == second["dataset_id"]


@pytest.mark.parametrize("ratios", [
    {"train": 80, "validation": 10},
    {"train": 80, "validation": 10, "evaluation": 20},
    {"train": -1, "validation": 51, "evaluation": 50},
])
def test_invalid_split_ratios_rejected(tmp_path, ratios):
    builder, manifest = make_stack(tmp_path)
    with pytest.raises(CzechLegalAIDatasetBuilderError):
        builder.build(
            [{"manifest_id": manifest["manifest_id"], "group_key": "family"}],
            dataset_name="invalid ratios", split_ratios=ratios,
        )


def test_duplicate_manifest_candidate_rejected(tmp_path):
    builder, manifest = make_stack(tmp_path)
    candidate = {"manifest_id": manifest["manifest_id"], "group_key": "family"}
    with pytest.raises(CzechLegalAIDatasetBuilderError):
        builder.build([candidate, candidate], dataset_name="duplicates")


def test_missing_group_key_rejected(tmp_path):
    builder, manifest = make_stack(tmp_path)
    with pytest.raises(CzechLegalAIDatasetBuilderError):
        builder.build([{"manifest_id": manifest["manifest_id"]}], dataset_name="no group")


def test_integrity_failure_after_gate_does_not_get_included(tmp_path, monkeypatch):
    builder, manifest = make_stack(tmp_path)
    original = builder.manifests.verify
    calls = {"count": 0}

    def changed(manifest_id):
        calls["count"] += 1
        if calls["count"] >= 2:
            return {"status": "integrity_mismatch"}
        return original(manifest_id)

    monkeypatch.setattr(builder.manifests, "verify", changed)
    result = builder.build(
        [{"manifest_id": manifest["manifest_id"], "group_key": "family"}],
        dataset_name="integrity change",
    )
    assert result["included_count"] == 0
    assert "SOURCE_INTEGRITY_CHANGED_AFTER_RIGHTS_CHECK" in result["rejected"][0]["reason_codes"]


def test_dataset_is_persisted_and_retrievable(tmp_path):
    builder, manifest = make_stack(tmp_path)
    result = builder.build(
        [{"manifest_id": manifest["manifest_id"], "group_key": "family"}],
        dataset_name="persisted",
    )
    fetched = builder.get_dataset(result["dataset_id"])
    assert fetched is not None
    assert fetched["items"] == result["items"]
    assert fetched["export_enabled"] is False


def test_missing_manifest_is_recorded_as_rejected(tmp_path):
    builder, _manifest = make_stack(tmp_path)
    result = builder.build(
        [{"manifest_id": "a" * 64, "group_key": "unknown-family"}],
        dataset_name="missing source",
    )
    assert result["rejected_count"] == 1
    assert result["rejected"][0]["reason_codes"] == ["SOURCE_MANIFEST_NOT_FOUND"]
