"""Offline tests for the Czech legal AI dataset quality auditor."""
from __future__ import annotations

import pytest

from worldcore.czech_legal_ai_dataset_quality_auditor import (
    CzechLegalAIDatasetQualityAuditor,
    CzechLegalAIDatasetQualityAuditorError,
)


def make_dataset(items):
    auditor = CzechLegalAIDatasetQualityAuditor()
    payload = {
        "schema_id": "GLOBALBROKERAI-CZ-LEGAL-AI-DATASET",
        "schema_version": "1.0.0",
        "dataset_name": "synthetic fixture",
        "jurisdiction_id": "CZ",
        "purpose": "commercial_ai_training",
        "split_seed": "fixture-seed",
        "split_ratios": {"train": 80, "validation": 10, "evaluation": 10},
        "candidate_count": len(items),
        "included_count": len(items),
        "rejected_count": 0,
        "split_counts": {
            split: sum(item["split"] == split for item in items)
            for split in ("train", "validation", "evaluation")
        },
        "items": items,
        "rejected": [],
        "export_enabled": False,
        "source_bytes_exported": False,
        "model_training_executed": False,
        "legal_rights_certified": False,
        "legal_content_verified": False,
        "legal_validity_verified": False,
    }
    dataset_id = auditor._canonical_hash(payload)
    return {
        "dataset_id": dataset_id,
        "items": items,
        "manifest": {**payload, "dataset_id": dataset_id, "created_at": "2026-01-01T00:00:00+00:00"},
    }


def item(manifest_id, group="act-family", split="train", raw_hash=None):
    return {
        "manifest_id": manifest_id,
        "rights_decision_id": "rights-decision",
        "source_id": "fixture-source",
        "external_document_id": "act-1",
        "artifact_kind": "official_artifact",
        "artifact_id": "act-1-version",
        "archive_id": "archive-1",
        "raw_sha256": raw_hash or ("b" * 64),
        "normalized_sha256": "c" * 64,
        "group_key": group,
        "split": split,
        "manifest_integrity_verified": True,
        "rights_gate_decision": "eligible",
    }


def evidence(manifest_id, *, chars=500, tokens=100, provision_ids=None, digest="c" * 64):
    return {
        "manifest_id": manifest_id,
        "text_char_count": chars,
        "token_count": tokens,
        "extracted_text_sha256": digest,
        "provision_ids": provision_ids or ["CZ-ACT-1-PAR-1"],
    }


def test_valid_dataset_passes_with_evidence():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    report = CzechLegalAIDatasetQualityAuditor().audit(
        dataset,
        quality_evidence=[evidence(first)],
        expected_provision_ids=["CZ-ACT-1-PAR-1"],
    )
    assert report["status"] == "passed"
    assert report["provision_coverage_percent"] == 100
    assert report["export_enabled"] is False


def test_missing_text_evidence_is_warning():
    dataset = make_dataset([item("a" * 64)])
    report = CzechLegalAIDatasetQualityAuditor().audit(dataset)
    assert report["status"] == "passed_with_warnings"
    assert report["text_evidence_missing_count"] == 1


def test_group_leakage_across_splits_fails():
    first, second = "a" * 64, "d" * 64
    dataset = make_dataset([
        item(first, group="same-act", split="train"),
        item(second, group="same-act", split="evaluation", raw_hash="e" * 64),
    ])
    report = CzechLegalAIDatasetQualityAuditor().audit(
        dataset, quality_evidence=[evidence(first), evidence(second)]
    )
    assert report["status"] == "failed"
    assert any(issue["code"] == "SOURCE_GROUP_SPLIT_LEAKAGE" for issue in report["issues"])


def test_duplicate_raw_hash_is_reported():
    first, second = "a" * 64, "d" * 64
    dataset = make_dataset([
        item(first, raw_hash="b" * 64),
        item(second, raw_hash="b" * 64),
    ])
    report = CzechLegalAIDatasetQualityAuditor().audit(
        dataset, quality_evidence=[evidence(first), evidence(second)]
    )
    assert report["duplicate_raw_content_count"] == 1
    assert report["status"] == "passed_with_warnings"


def test_text_hash_mismatch_fails():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    report = CzechLegalAIDatasetQualityAuditor().audit(
        dataset, quality_evidence=[evidence(first, digest="f" * 64)]
    )
    assert report["text_hash_mismatch_count"] == 1
    assert report["status"] == "failed"


def test_low_text_metrics_warn():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    report = CzechLegalAIDatasetQualityAuditor().audit(
        dataset, quality_evidence=[evidence(first, chars=20, tokens=3)]
    )
    assert report["low_text_quality_count"] == 1
    assert report["status"] == "passed_with_warnings"


def test_provision_coverage_uses_explicit_denominator():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    report = CzechLegalAIDatasetQualityAuditor().audit(
        dataset,
        quality_evidence=[evidence(first, provision_ids=["P1", "P2"])],
        expected_provision_ids=["P1", "P2", "P3", "P4"],
    )
    assert report["expected_provision_count"] == 4
    assert report["observed_provision_count"] == 2
    assert report["provision_coverage_percent"] == 50


def test_dataset_manifest_tampering_is_detected():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    dataset["manifest"]["dataset_name"] = "tampered"
    report = CzechLegalAIDatasetQualityAuditor().audit(dataset)
    assert report["status"] == "failed"
    assert any(issue["code"] == "DATASET_MANIFEST_HASH_MISMATCH" for issue in report["issues"])


def test_duplicate_quality_evidence_rejected():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    with pytest.raises(CzechLegalAIDatasetQualityAuditorError):
        CzechLegalAIDatasetQualityAuditor().audit(
            dataset, quality_evidence=[evidence(first), evidence(first)]
        )


def test_invalid_quality_metrics_rejected():
    first = "a" * 64
    dataset = make_dataset([item(first)])
    bad = evidence(first)
    bad["token_count"] = -1
    with pytest.raises(CzechLegalAIDatasetQualityAuditorError):
        CzechLegalAIDatasetQualityAuditor().audit(dataset, quality_evidence=[bad])


import pytest
