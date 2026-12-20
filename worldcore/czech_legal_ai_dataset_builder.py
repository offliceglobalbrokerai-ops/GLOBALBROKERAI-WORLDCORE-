"""Reproducible, rights-gated manifests for Czech legal AI datasets.

The builder records candidate membership and deterministic splits only. It never
exports source bytes, trains a model, interprets licences, or certifies legal validity.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Iterable

from .czech_legal_ai_training_rights_gate import CzechLegalAITrainingRightsGate
from .czech_legal_source_snapshot_manifest import CzechLegalSourceSnapshotManifest

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SPLITS = {"train", "validation", "evaluation"}


class CzechLegalAIDatasetBuilderError(ValueError):
    """Invalid dataset build request or inconsistent candidate metadata."""


class CzechLegalAIDatasetBuilder:
    """Create immutable candidate dataset manifests after rights and integrity checks."""

    SCHEMA_ID = "GLOBALBROKERAI-CZ-LEGAL-AI-DATASET"
    SCHEMA_VERSION = "1.0.0"

    def __init__(
        self,
        manifests: CzechLegalSourceSnapshotManifest,
        rights_gate: CzechLegalAITrainingRightsGate,
        database_path: str | Path = "data/worldcore.db",
    ) -> None:
        self.manifests = manifests
        self.rights_gate = rights_gate
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection: sqlite3.Connection | None = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=30)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS czech_legal_ai_datasets (
                    dataset_id TEXT PRIMARY KEY,
                    schema_id TEXT NOT NULL,
                    schema_version TEXT NOT NULL,
                    jurisdiction_id TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    split_seed TEXT NOT NULL,
                    split_ratios_json TEXT NOT NULL,
                    candidate_count INTEGER NOT NULL,
                    included_count INTEGER NOT NULL,
                    rejected_count INTEGER NOT NULL,
                    items_json TEXT NOT NULL,
                    manifest_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    export_enabled INTEGER NOT NULL CHECK(export_enabled = 0),
                    legal_rights_certified INTEGER NOT NULL CHECK(legal_rights_certified = 0)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_cz_legal_ai_datasets_created
                ON czech_legal_ai_datasets(created_at, dataset_id)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _canonical_hash(value: Any) -> str:
        encoded = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    @staticmethod
    def _validate_split_ratios(ratios: dict[str, int]) -> dict[str, int]:
        if not isinstance(ratios, dict) or set(ratios) != _SPLITS:
            raise CzechLegalAIDatasetBuilderError(
                "split_ratios must contain train, validation and evaluation"
            )
        if any(type(value) is not int or value < 0 for value in ratios.values()):
            raise CzechLegalAIDatasetBuilderError("split ratios must be non-negative integers")
        if sum(ratios.values()) != 100:
            raise CzechLegalAIDatasetBuilderError("split ratios must sum to 100")
        if ratios["train"] < 1:
            raise CzechLegalAIDatasetBuilderError("train split must be at least 1 percent")
        return {key: ratios[key] for key in ("train", "validation", "evaluation")}

    @staticmethod
    def _validate_candidates(candidates: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
        normalized: list[dict[str, str]] = []
        seen: set[str] = set()
        for index, candidate in enumerate(candidates):
            if not isinstance(candidate, dict):
                raise CzechLegalAIDatasetBuilderError(f"candidate {index} must be an object")
            manifest_id = candidate.get("manifest_id")
            group_key = candidate.get("group_key")
            if not isinstance(manifest_id, str) or not _SHA256.fullmatch(manifest_id):
                raise CzechLegalAIDatasetBuilderError(
                    f"candidate {index} has an invalid manifest_id"
                )
            if not isinstance(group_key, str) or not group_key.strip() or len(group_key) > 500:
                raise CzechLegalAIDatasetBuilderError(
                    f"candidate {index} requires a stable group_key"
                )
            if manifest_id in seen:
                raise CzechLegalAIDatasetBuilderError("duplicate manifest_id in candidates")
            seen.add(manifest_id)
            normalized.append({
                "manifest_id": manifest_id,
                "group_key": group_key.strip(),
            })
        return normalized

    @staticmethod
    def _assign_split(group_key: str, seed: str, ratios: dict[str, int]) -> str:
        digest = hashlib.sha256(f"{seed}\0{group_key}".encode("utf-8")).digest()
        bucket = int.from_bytes(digest[:8], "big") % 100
        if bucket < ratios["train"]:
            return "train"
        if bucket < ratios["train"] + ratios["validation"]:
            return "validation"
        return "evaluation"

    def build(
        self,
        candidates: Iterable[dict[str, Any]],
        *,
        dataset_name: str,
        purpose: str = "commercial_ai_training",
        split_seed: str = "globalbrokerai-cz-v1",
        split_ratios: dict[str, int] | None = None,
        require_redistribution: bool = True,
        max_candidates: int = 100000,
    ) -> dict[str, Any]:
        if not isinstance(dataset_name, str) or not dataset_name.strip() or len(dataset_name) > 200:
            raise CzechLegalAIDatasetBuilderError("dataset_name must contain 1..200 characters")
        if purpose not in self.rights_gate.PURPOSES:
            raise CzechLegalAIDatasetBuilderError("unsupported dataset purpose")
        if not isinstance(split_seed, str) or not split_seed.strip() or len(split_seed) > 200:
            raise CzechLegalAIDatasetBuilderError("split_seed must contain 1..200 characters")
        if not isinstance(require_redistribution, bool):
            raise CzechLegalAIDatasetBuilderError("require_redistribution must be boolean")
        if not 1 <= max_candidates <= 100000:
            raise CzechLegalAIDatasetBuilderError("max_candidates must be between 1 and 100000")

        candidate_list = self._validate_candidates(candidates)
        if len(candidate_list) > max_candidates:
            raise CzechLegalAIDatasetBuilderError("candidate batch exceeds max_candidates")
        ratios = self._validate_split_ratios(
            split_ratios or {"train": 80, "validation": 10, "evaluation": 10}
        )

        items: list[dict[str, Any]] = []
        rejected: list[dict[str, Any]] = []
        for candidate in candidate_list:
            manifest_id = candidate["manifest_id"]
            manifest = self.manifests.get(manifest_id)
            if manifest is None:
                rejected.append({
                    **candidate, "reason_codes": ["SOURCE_MANIFEST_NOT_FOUND"]
                })
                continue

            decision = self.rights_gate.evaluate(
                manifest_id,
                purpose=purpose,
                require_redistribution=require_redistribution,
            )
            if decision.get("decision") != "eligible":
                rejected.append({
                    **candidate,
                    "rights_decision_id": decision.get("decision_id"),
                    "reason_codes": decision.get("reason_codes", ["RIGHTS_GATE_REJECTED"]),
                })
                continue

            integrity = self.manifests.verify(manifest_id)
            if integrity.get("status") != "verified":
                rejected.append({
                    **candidate,
                    "rights_decision_id": decision.get("decision_id"),
                    "reason_codes": ["SOURCE_INTEGRITY_CHANGED_AFTER_RIGHTS_CHECK"],
                })
                continue

            # Re-read the decision ledger to ensure the stored approval is still present.
            stored_decision = self.rights_gate.get_decision(decision["decision_id"])
            if not stored_decision or stored_decision.get("decision") != "eligible":
                rejected.append({
                    **candidate,
                    "rights_decision_id": decision.get("decision_id"),
                    "reason_codes": ["RIGHTS_DECISION_NOT_PERSISTED"],
                })
                continue

            split = self._assign_split(candidate["group_key"], split_seed, ratios)
            items.append({
                "manifest_id": manifest_id,
                "rights_decision_id": decision["decision_id"],
                "source_id": manifest["source_id"],
                "external_document_id": manifest["external_document_id"],
                "artifact_kind": manifest["artifact_kind"],
                "artifact_id": manifest["artifact_id"],
                "archive_id": manifest["archive_id"],
                "raw_sha256": manifest["raw_sha256"],
                "normalized_sha256": manifest.get("normalized_sha256"),
                "group_key": candidate["group_key"],
                "split": split,
                "manifest_integrity_verified": True,
                "rights_gate_decision": "eligible",
            })

        items.sort(key=lambda item: item["manifest_id"])
        rejected.sort(key=lambda item: item["manifest_id"])
        split_counts = {split: sum(item["split"] == split for item in items) for split in (
            "train", "validation", "evaluation"
        )}
        payload = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "dataset_name": dataset_name.strip(),
            "jurisdiction_id": "CZ",
            "purpose": purpose,
            "split_seed": split_seed,
            "split_ratios": ratios,
            "candidate_count": len(candidate_list),
            "included_count": len(items),
            "rejected_count": len(rejected),
            "split_counts": split_counts,
            "items": items,
            "rejected": rejected,
            "export_enabled": False,
            "source_bytes_exported": False,
            "model_training_executed": False,
            "legal_rights_certified": False,
            "legal_content_verified": False,
            "legal_validity_verified": False,
        }
        dataset_id = self._canonical_hash(payload)
        created_at = datetime.now(timezone.utc).isoformat()
        stored_manifest = {**payload, "dataset_id": dataset_id, "created_at": created_at}
        items_json = json.dumps(items, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        manifest_json = json.dumps(
            stored_manifest, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM czech_legal_ai_datasets WHERE dataset_id=?", (dataset_id,)
            ).fetchone()
            if existing is None:
                db.execute("""
                    INSERT INTO czech_legal_ai_datasets (
                        dataset_id, schema_id, schema_version, jurisdiction_id, purpose,
                        split_seed, split_ratios_json, candidate_count, included_count,
                        rejected_count, items_json, manifest_json, created_at,
                        export_enabled, legal_rights_certified
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0)
                """, (
                    dataset_id, self.SCHEMA_ID, self.SCHEMA_VERSION, "CZ", purpose,
                    split_seed, json.dumps(ratios, sort_keys=True), len(candidate_list),
                    len(items), len(rejected), items_json, manifest_json, created_at,
                ))
                existing = db.execute(
                    "SELECT * FROM czech_legal_ai_datasets WHERE dataset_id=?", (dataset_id,)
                ).fetchone()
            db.commit()
        return self._decode(existing) or {}

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["split_ratios"] = json.loads(result.pop("split_ratios_json"))
        result["items"] = json.loads(result.pop("items_json"))
        result["manifest"] = json.loads(result.pop("manifest_json"))
        result["export_enabled"] = bool(result["export_enabled"])
        result["legal_rights_certified"] = bool(result["legal_rights_certified"])
        return result

    def get_dataset(self, dataset_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM czech_legal_ai_datasets WHERE dataset_id=?", (dataset_id,)
            ).fetchone()
        return self._decode(row)

    def list_datasets(self, *, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset non-negative")
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM czech_legal_ai_datasets ORDER BY created_at, dataset_id "
                "LIMIT ? OFFSET ?", (limit, offset)
            ).fetchall()
        return [self._decode(row) or {} for row in rows]

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS dataset_count,
                       COALESCE(SUM(candidate_count), 0) AS candidate_count,
                       COALESCE(SUM(included_count), 0) AS included_count,
                       COALESCE(SUM(rejected_count), 0) AS rejected_count
                FROM czech_legal_ai_datasets
            """).fetchone()
        return {
            "dataset_count": row["dataset_count"],
            "candidate_count": row["candidate_count"],
            "included_count": row["included_count"],
            "rejected_count": row["rejected_count"],
            "dataset_export_enabled": False,
            "model_training_executed": False,
            "legal_rights_certified": False,
        }
