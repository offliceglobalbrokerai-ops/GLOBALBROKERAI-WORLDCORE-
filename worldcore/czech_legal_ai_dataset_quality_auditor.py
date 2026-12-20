"""Quality and leakage auditor for Czech legal AI dataset manifests.

The auditor evaluates manifest structure and caller-supplied extraction evidence.
It does not read source bytes, validate legal meaning, or certify corpus completeness.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from typing import Any, Iterable

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ALLOWED_SPLITS = {"train", "validation", "evaluation"}


class CzechLegalAIDatasetQualityAuditorError(ValueError):
    """Invalid dataset or quality evidence supplied to the auditor."""


class CzechLegalAIDatasetQualityAuditor:
    """Audit dataset manifests, duplicate signals, coverage and split leakage."""

    SCHEMA_ID = "GLOBALBROKERAI-CZ-LEGAL-AI-DATASET-QUALITY-AUDIT"
    SCHEMA_VERSION = "1.0.0"

    @staticmethod
    def _canonical_hash(value: Any) -> str:
        payload = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    @staticmethod
    def _normalize_evidence(
        quality_evidence: Iterable[dict[str, Any]] | None,
    ) -> dict[str, dict[str, Any]]:
        normalized: dict[str, dict[str, Any]] = {}
        for index, evidence in enumerate(quality_evidence or []):
            if not isinstance(evidence, dict):
                raise CzechLegalAIDatasetQualityAuditorError(
                    f"quality evidence {index} must be an object"
                )
            manifest_id = evidence.get("manifest_id")
            if not isinstance(manifest_id, str) or not _SHA256.fullmatch(manifest_id):
                raise CzechLegalAIDatasetQualityAuditorError(
                    f"quality evidence {index} has an invalid manifest_id"
                )
            if manifest_id in normalized:
                raise CzechLegalAIDatasetQualityAuditorError(
                    "duplicate quality evidence for manifest_id"
                )
            char_count = evidence.get("text_char_count")
            if char_count is not None and (type(char_count) is not int or char_count < 0):
                raise CzechLegalAIDatasetQualityAuditorError(
                    "text_char_count must be a non-negative integer"
                )
            token_count = evidence.get("token_count")
            if token_count is not None and (type(token_count) is not int or token_count < 0):
                raise CzechLegalAIDatasetQualityAuditorError(
                    "token_count must be a non-negative integer"
                )
            text_hash = evidence.get("extracted_text_sha256")
            if text_hash is not None and (
                not isinstance(text_hash, str) or not _SHA256.fullmatch(text_hash)
            ):
                raise CzechLegalAIDatasetQualityAuditorError(
                    "extracted_text_sha256 must be lowercase SHA-256"
                )
            provisions = evidence.get("provision_ids", [])
            if not isinstance(provisions, list) or any(
                not isinstance(item, str) or not item.strip() for item in provisions
            ):
                raise CzechLegalAIDatasetQualityAuditorError(
                    "provision_ids must be a list of non-empty strings"
                )
            normalized[manifest_id] = {
                **evidence,
                "provision_ids": sorted(set(provisions)),
            }
        return normalized

    @staticmethod
    def _dataset_payload(dataset: dict[str, Any]) -> dict[str, Any]:
        manifest = dataset.get("manifest")
        if not isinstance(manifest, dict):
            raise CzechLegalAIDatasetQualityAuditorError(
                "dataset must include the stored manifest object"
            )
        payload = dict(manifest)
        payload.pop("dataset_id", None)
        payload.pop("created_at", None)
        return payload

    def audit(
        self,
        dataset: dict[str, Any],
        *,
        quality_evidence: Iterable[dict[str, Any]] | None = None,
        expected_provision_ids: Iterable[str] | None = None,
        minimum_text_characters: int = 100,
        minimum_token_count: int = 20,
    ) -> dict[str, Any]:
        if not isinstance(dataset, dict):
            raise CzechLegalAIDatasetQualityAuditorError("dataset must be an object")
        if type(minimum_text_characters) is not int or minimum_text_characters < 0:
            raise CzechLegalAIDatasetQualityAuditorError(
                "minimum_text_characters must be a non-negative integer"
            )
        if type(minimum_token_count) is not int or minimum_token_count < 0:
            raise CzechLegalAIDatasetQualityAuditorError(
                "minimum_token_count must be a non-negative integer"
            )
        expected = set(expected_provision_ids or [])
        if any(not isinstance(item, str) or not item.strip() for item in expected):
            raise CzechLegalAIDatasetQualityAuditorError(
                "expected_provision_ids must contain non-empty strings"
            )
        evidence_by_id = self._normalize_evidence(quality_evidence)

        issues: list[dict[str, Any]] = []
        items = dataset.get("items")
        if not isinstance(items, list):
            raise CzechLegalAIDatasetQualityAuditorError("dataset.items must be a list")
        dataset_id = dataset.get("dataset_id")
        if not isinstance(dataset_id, str) or not _SHA256.fullmatch(dataset_id):
            issues.append({"code": "DATASET_ID_INVALID", "severity": "error"})
        else:
            payload = self._dataset_payload(dataset)
            computed_id = self._canonical_hash(payload)
            if computed_id != dataset_id:
                issues.append({
                    "code": "DATASET_MANIFEST_HASH_MISMATCH",
                    "severity": "error",
                    "expected": dataset_id,
                    "actual": computed_id,
                })

        manifest = dataset.get("manifest", {})
        if manifest.get("jurisdiction_id") != "CZ":
            issues.append({"code": "JURISDICTION_NOT_CZ", "severity": "error"})
        if manifest.get("export_enabled") is not False:
            issues.append({"code": "UNEXPECTED_EXPORT_ENABLED", "severity": "error"})
        if manifest.get("legal_rights_certified") is not False:
            issues.append({"code": "LEGAL_RIGHTS_CERTIFICATION_FLAG_UNSAFE", "severity": "error"})

        seen_ids: set[str] = set()
        group_splits: dict[str, set[str]] = defaultdict(set)
        raw_hashes: dict[str, list[str]] = defaultdict(list)
        artifact_keys: dict[tuple[str, str], list[str]] = defaultdict(list)
        observed_provisions: set[str] = set()
        text_checked = 0
        text_missing = 0
        low_text_quality = 0
        hash_mismatch_count = 0
        for index, item in enumerate(items):
            if not isinstance(item, dict):
                issues.append({
                    "code": "DATASET_ITEM_INVALID", "severity": "error", "index": index
                })
                continue
            manifest_id = item.get("manifest_id")
            if not isinstance(manifest_id, str) or not _SHA256.fullmatch(manifest_id):
                issues.append({
                    "code": "ITEM_MANIFEST_ID_INVALID", "severity": "error", "index": index
                })
                continue
            if manifest_id in seen_ids:
                issues.append({
                    "code": "DUPLICATE_MANIFEST_ID", "severity": "error",
                    "manifest_id": manifest_id,
                })
            seen_ids.add(manifest_id)
            group_key = item.get("group_key")
            split = item.get("split")
            if not isinstance(group_key, str) or not group_key.strip():
                issues.append({
                    "code": "GROUP_KEY_MISSING", "severity": "error",
                    "manifest_id": manifest_id,
                })
            elif split in _ALLOWED_SPLITS:
                group_splits[group_key].add(split)
            else:
                issues.append({
                    "code": "SPLIT_INVALID", "severity": "error",
                    "manifest_id": manifest_id,
                })

            raw_hash = item.get("raw_sha256")
            if not isinstance(raw_hash, str) or not _SHA256.fullmatch(raw_hash):
                issues.append({
                    "code": "RAW_HASH_MISSING_OR_INVALID", "severity": "error",
                    "manifest_id": manifest_id,
                })
            else:
                raw_hashes[raw_hash].append(manifest_id)
            artifact_id = item.get("artifact_id")
            artifact_kind = item.get("artifact_kind")
            if isinstance(artifact_id, str) and isinstance(artifact_kind, str):
                artifact_keys[(artifact_kind, artifact_id)].append(manifest_id)
            if item.get("manifest_integrity_verified") is not True:
                issues.append({
                    "code": "SOURCE_INTEGRITY_NOT_VERIFIED", "severity": "error",
                    "manifest_id": manifest_id,
                })
            if item.get("rights_gate_decision") != "eligible":
                issues.append({
                    "code": "RIGHTS_GATE_NOT_ELIGIBLE", "severity": "error",
                    "manifest_id": manifest_id,
                })

            evidence = evidence_by_id.get(manifest_id)
            if evidence is None:
                text_missing += 1
                issues.append({
                    "code": "TEXT_QUALITY_EVIDENCE_MISSING", "severity": "warning",
                    "manifest_id": manifest_id,
                })
                continue
            text_checked += 1
            char_count = evidence.get("text_char_count")
            token_count = evidence.get("token_count")
            if char_count is None or token_count is None:
                low_text_quality += 1
                issues.append({
                    "code": "TEXT_METRICS_INCOMPLETE", "severity": "warning",
                    "manifest_id": manifest_id,
                })
            elif char_count < minimum_text_characters or token_count < minimum_token_count:
                low_text_quality += 1
                issues.append({
                    "code": "TEXT_BELOW_MINIMUM_QUALITY", "severity": "warning",
                    "manifest_id": manifest_id,
                    "text_char_count": char_count,
                    "token_count": token_count,
                })
            expected_text_hash = item.get("normalized_sha256")
            evidence_hash = evidence.get("extracted_text_sha256")
            if expected_text_hash and evidence_hash and expected_text_hash != evidence_hash:
                hash_mismatch_count += 1
                issues.append({
                    "code": "NORMALIZED_TEXT_HASH_MISMATCH", "severity": "error",
                    "manifest_id": manifest_id,
                })
            observed_provisions.update(evidence["provision_ids"])

        for group_key, splits in sorted(group_splits.items()):
            if len(splits) > 1:
                issues.append({
                    "code": "SOURCE_GROUP_SPLIT_LEAKAGE", "severity": "error",
                    "group_key": group_key, "splits": sorted(splits),
                })
        duplicate_raw_count = 0
        for digest, manifest_ids in sorted(raw_hashes.items()):
            if len(manifest_ids) > 1:
                duplicate_raw_count += len(manifest_ids) - 1
                issues.append({
                    "code": "DUPLICATE_RAW_CONTENT_HASH", "severity": "warning",
                    "raw_sha256": digest, "manifest_ids": sorted(manifest_ids),
                })
        duplicate_artifact_count = 0
        for (kind, artifact_id), manifest_ids in sorted(artifact_keys.items()):
            if len(manifest_ids) > 1:
                duplicate_artifact_count += len(manifest_ids) - 1
                issues.append({
                    "code": "DUPLICATE_ARTIFACT_ID", "severity": "warning",
                    "artifact_kind": kind, "artifact_id": artifact_id,
                    "manifest_ids": sorted(manifest_ids),
                })

        missing_provisions = sorted(expected - observed_provisions)
        unexpected_provisions = sorted(observed_provisions - expected) if expected else []
        if missing_provisions:
            issues.append({
                "code": "EXPECTED_PROVISION_COVERAGE_GAP", "severity": "warning",
                "missing_count": len(missing_provisions),
                "missing_provision_ids": missing_provisions,
            })
        if unexpected_provisions:
            issues.append({
                "code": "UNEXPECTED_PROVISION_IDS", "severity": "warning",
                "unexpected_count": len(unexpected_provisions),
                "provision_ids": unexpected_provisions,
            })

        declared_count = manifest.get("included_count")
        if declared_count != len(items):
            issues.append({
                "code": "INCLUDED_COUNT_MISMATCH", "severity": "error",
                "declared": declared_count, "actual": len(items),
            })
        declared_splits = manifest.get("split_counts", {})
        actual_splits = {
            split: sum(item.get("split") == split for item in items if isinstance(item, dict))
            for split in sorted(_ALLOWED_SPLITS)
        }
        if declared_splits != actual_splits:
            issues.append({
                "code": "SPLIT_COUNTS_MISMATCH", "severity": "error",
                "declared": declared_splits, "actual": actual_splits,
            })

        errors = sum(issue["severity"] == "error" for issue in issues)
        warnings = sum(issue["severity"] == "warning" for issue in issues)
        status = "failed" if errors else "passed_with_warnings" if warnings else "passed"
        coverage = None
        if expected:
            coverage = round(
                len(expected & observed_provisions) / len(expected) * 100, 2
            )
        report_payload = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "dataset_id": dataset_id,
            "status": status,
            "item_count": len(items),
            "text_evidence_count": text_checked,
            "text_evidence_missing_count": text_missing,
            "low_text_quality_count": low_text_quality,
            "text_hash_mismatch_count": hash_mismatch_count,
            "duplicate_raw_content_count": duplicate_raw_count,
            "duplicate_artifact_count": duplicate_artifact_count,
            "expected_provision_count": len(expected),
            "observed_provision_count": (
                len(expected & observed_provisions) if expected else len(observed_provisions)
            ),
            "provision_coverage_percent": coverage,
            "missing_provision_ids": missing_provisions,
            "unexpected_provision_ids": unexpected_provisions,
            "issues": issues,
            "export_enabled": False,
            "legal_content_verified": False,
            "legal_validity_verified": False,
            "database_completeness_certified": False,
        }
        report_payload["audit_id"] = self._canonical_hash(report_payload)
        return report_payload
