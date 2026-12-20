from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import pytest

from worldcore.czech_legal_source_snapshot_manifest import (
    CzechLegalSourceSnapshotManifest,
    CzechLegalSourceSnapshotManifestError,
)
from worldcore.legal_raw_archive import LegalRawArchive, RawLegalDocument


def _setup(tmp_path):
    archive = LegalRawArchive(
        storage_root=tmp_path / "objects",
        database_path=str(tmp_path / "archive.sqlite"),
    )
    payload = b'{"official":"source","version":1}'
    record = archive.archive(
        RawLegalDocument(
            jurisdiction_id="CZ",
            source_id="CZ-ESBIRKA-OPEN",
            external_document_id="/sb/2026/123",
            source_url="https://e-sbirka.gov.cz/sb/2026/123",
            rights_status="permitted",
            media_type="application/json",
            language="cs",
        ),
        payload,
    )
    manifest = CzechLegalSourceSnapshotManifest(
        archive, database_path=str(tmp_path / "manifest.sqlite")
    )
    return archive, record, payload, manifest


def _create(manifest, record, **overrides):
    args = {
        "archive_id": record["archive_id"],
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "artifact_kind": "raw_source",
        "artifact_id": "CZ:SB:2026:123:RAW",
        "rights_status": "permitted",
        "rights_basis": "Reviewed source terms reference",
        "rights_assessed_by": "reviewer-1",
        "rights_assessed_at": datetime.now(timezone.utc).isoformat(),
        "commercial_use_status": "permitted",
        "ai_training_use_status": "unknown",
        "redistribution_status": "restricted",
        "normalized_sha256": None,
        "transformation_schema_id": None,
        "transformation_schema_version": None,
        "importer_id": None,
        "temporal_version_id": None,
        "artifact_review_id": None,
        "terms_url": "https://e-sbirka.gov.cz/restful-api",
        "notes": "Metadata only; AI training permission not established.",
    }
    args.update(overrides)
    return manifest.create(**args)


def test_create_and_verify_manifest(tmp_path):
    archive, record, payload, manifest = _setup(tmp_path)
    item = _create(manifest, record)
    assert item["raw_sha256"] == hashlib.sha256(payload).hexdigest()
    assert item["archive_rights_status"] == "permitted"
    assert item["ai_training_use_status"] == "unknown"
    assert manifest.verify(item["manifest_id"])["status"] == "verified"
    assert manifest.verify(item["manifest_id"])["rights_granted"] is False


def test_identical_manifest_creation_is_idempotent(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    first = _create(manifest, record)
    second = _create(manifest, record, retrieved_at=first["retrieved_at"],
                     rights_assessed_at=first["rights_assessed_at"])
    assert second["manifest_id"] == first["manifest_id"]
    assert manifest.status()["manifest_count"] == 1


def test_archive_metadata_must_match_czech_jurisdiction(tmp_path):
    archive = LegalRawArchive(storage_root=tmp_path / "objects",
                              database_path=str(tmp_path / "archive.sqlite"))
    record = archive.archive(
        RawLegalDocument(jurisdiction_id="SK", source_id="SK-SOURCE",
                         external_document_id="act-1",
                         source_url="https://example.org/act",
                         rights_status="unknown"),
        b"source",
    )
    manifest = CzechLegalSourceSnapshotManifest(archive, str(tmp_path / "manifest.sqlite"))
    with pytest.raises(CzechLegalSourceSnapshotManifestError):
        manifest.create(archive_id=record["archive_id"],
                        retrieved_at=datetime.now(timezone.utc).isoformat(),
                        artifact_kind="raw_source", artifact_id="act-1")


def test_unknown_ai_training_rights_are_not_inferred_from_general_permission(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    item = _create(manifest, record, ai_training_use_status="unknown")
    assert item["rights_status"] == "permitted"
    assert item["commercial_use_status"] == "permitted"
    assert item["ai_training_use_status"] == "unknown"


def test_invalid_hash_is_rejected(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    with pytest.raises(CzechLegalSourceSnapshotManifestError):
        _create(manifest, record, normalized_sha256="not-a-hash")


def test_non_unknown_rights_require_basis(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    with pytest.raises(CzechLegalSourceSnapshotManifestError):
        _create(manifest, record, rights_basis=None)


def test_timezone_is_required(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    with pytest.raises(CzechLegalSourceSnapshotManifestError):
        _create(manifest, record, retrieved_at="2026-12-20T10:00:00")


def test_archive_byte_tampering_is_detected(tmp_path):
    archive, record, _, manifest = _setup(tmp_path)
    item = _create(manifest, record)
    stored = archive._object_path(record["content_sha256"])
    stored.write_bytes(b"tampered")
    result = manifest.verify(item["manifest_id"])
    assert result["status"] == "archive_bytes_invalid"
    assert result["raw_bytes_verified"] is False


def test_list_filters_and_limits(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    item = _create(manifest, record)
    assert manifest.list_manifests(archive_id=record["archive_id"]) == [item]
    with pytest.raises(ValueError):
        manifest.list_manifests(limit=0)


def test_usage_permission_requires_assessment_provenance(tmp_path):
    _, record, _, manifest = _setup(tmp_path)
    with pytest.raises(CzechLegalSourceSnapshotManifestError):
        _create(manifest, record, ai_training_use_status="permitted",
                rights_assessed_by=None, rights_assessed_at=None)
