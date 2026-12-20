"""Fail-closed rights gate for Czech legal AI training dataset candidates.

This module evaluates manifest records; it does not interpret licences itself.
A caller-supplied policy verifier must confirm the legal basis, lawful access,
applicable rights reservations and intended use before a candidate can pass.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Any, Callable, Iterable

from .czech_legal_source_snapshot_manifest import CzechLegalSourceSnapshotManifest

RightsPolicyVerifier = Callable[[dict[str, Any], str], bool | dict[str, Any]]


class CzechLegalAITrainingRightsGateError(ValueError):
    """Raised for invalid rights-gate input or inconsistent state."""


class CzechLegalAITrainingRightsGate:
    """Append-only decision ledger for Czech AI-training dataset eligibility."""

    SCHEMA_ID = "GLOBALBROKERAI-CZ-AI-TRAINING-RIGHTS-GATE"
    SCHEMA_VERSION = "1.0.0"
    PURPOSES = {"commercial_ai_training", "noncommercial_research"}
    ELIGIBLE_ARTIFACT_KINDS = {
        "raw_source", "official_artifact", "normalized_structure",
        "temporal_version", "amendment_dataset", "case_law_dataset",
    }

    def __init__(
        self,
        manifests: CzechLegalSourceSnapshotManifest,
        rights_policy_verifier: RightsPolicyVerifier | None,
        database_path: str | Path = "data/worldcore.db",
    ) -> None:
        self.manifests = manifests
        self.rights_policy_verifier = rights_policy_verifier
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
                CREATE TABLE IF NOT EXISTS czech_legal_ai_training_rights_decisions (
                    decision_id TEXT PRIMARY KEY,
                    manifest_id TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason_codes_json TEXT NOT NULL,
                    manifest_integrity_status TEXT NOT NULL,
                    policy_verifier_status TEXT NOT NULL,
                    policy_evidence_json TEXT,
                    decided_at TEXT NOT NULL,
                    schema_id TEXT NOT NULL,
                    schema_version TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_cz_ai_rights_manifest
                ON czech_legal_ai_training_rights_decisions(manifest_id, decided_at)
            """)

    def _connect(self) -> sqlite3.Connection:
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["reason_codes"] = json.loads(result.pop("reason_codes_json"))
        evidence = result.pop("policy_evidence_json")
        result["policy_evidence"] = json.loads(evidence) if evidence else None
        return result

    @staticmethod
    def _decision_id(payload: dict[str, Any]) -> str:
        import hashlib
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def evaluate(
        self,
        manifest_id: str,
        *,
        purpose: str = "commercial_ai_training",
        require_redistribution: bool = True,
    ) -> dict[str, Any]:
        if not isinstance(manifest_id, str) or not manifest_id.strip():
            raise CzechLegalAITrainingRightsGateError("manifest_id is required")
        if purpose not in self.PURPOSES:
            raise CzechLegalAITrainingRightsGateError("unsupported training purpose")
        if not isinstance(require_redistribution, bool):
            raise CzechLegalAITrainingRightsGateError("require_redistribution must be boolean")

        manifest = self.manifests.get(manifest_id)
        if manifest is None:
            raise KeyError(manifest_id)
        reasons: list[str] = []
        integrity = self.manifests.verify(manifest_id)
        if integrity.get("status") != "verified":
            reasons.append("MANIFEST_OR_ARCHIVE_INTEGRITY_NOT_VERIFIED")
        if manifest.get("jurisdiction_id") != "CZ":
            reasons.append("JURISDICTION_NOT_CZ")
        if manifest.get("artifact_kind") not in self.ELIGIBLE_ARTIFACT_KINDS:
            reasons.append("ARTIFACT_KIND_NOT_ELIGIBLE")
        if manifest.get("ai_training_use_status") != "permitted":
            reasons.append("AI_TRAINING_PERMISSION_NOT_EXPLICITLY_PERMITTED")
        if purpose == "commercial_ai_training" and manifest.get("commercial_use_status") != "permitted":
            reasons.append("COMMERCIAL_USE_NOT_EXPLICITLY_PERMITTED")
        if require_redistribution and manifest.get("redistribution_status") != "permitted":
            reasons.append("REDISTRIBUTION_NOT_EXPLICITLY_PERMITTED")
        if manifest.get("rights_status") != "permitted":
            reasons.append("GENERAL_RIGHTS_STATUS_NOT_PERMITTED")
        if not manifest.get("rights_basis"):
            reasons.append("RIGHTS_BASIS_MISSING")
        if not manifest.get("rights_assessed_by") or not manifest.get("rights_assessed_at"):
            reasons.append("RIGHTS_ASSESSMENT_PROVENANCE_MISSING")

        verifier_status = "not_run"
        policy_evidence: dict[str, Any] | None = None
        if self.rights_policy_verifier is None:
            reasons.append("LEGAL_POLICY_VERIFIER_NOT_CONFIGURED")
        else:
            try:
                result = self.rights_policy_verifier(dict(manifest), purpose)
                if isinstance(result, dict):
                    policy_evidence = result
                    passed = result.get("verified") is True
                else:
                    passed = result is True
                verifier_status = "passed" if passed else "failed"
                if not passed:
                    reasons.append("LEGAL_POLICY_VERIFICATION_FAILED")
            except Exception as exc:
                verifier_status = "error"
                policy_evidence = {"error_type": type(exc).__name__}
                reasons.append("LEGAL_POLICY_VERIFICATION_ERROR")

        decision = "eligible" if not reasons else "rejected"
        decided_at = datetime.now(timezone.utc).isoformat()
        identity = {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "manifest_id": manifest_id,
            "purpose": purpose,
            "require_redistribution": require_redistribution,
            "decision": decision,
            "reason_codes": reasons,
            "manifest_integrity_status": integrity.get("status", "unknown"),
            "policy_verifier_status": verifier_status,
            "policy_evidence": policy_evidence,
        }
        decision_id = self._decision_id(identity)
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT * FROM czech_legal_ai_training_rights_decisions WHERE decision_id=?",
                (decision_id,),
            ).fetchone()
            if existing is None:
                db.execute("""
                    INSERT INTO czech_legal_ai_training_rights_decisions (
                        decision_id, manifest_id, purpose, decision, reason_codes_json,
                        manifest_integrity_status, policy_verifier_status,
                        policy_evidence_json, decided_at, schema_id, schema_version
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    decision_id, manifest_id, purpose, decision,
                    json.dumps(reasons, separators=(",", ":")),
                    integrity.get("status", "unknown"), verifier_status,
                    json.dumps(policy_evidence, sort_keys=True, separators=(",", ":"))
                    if policy_evidence is not None else None,
                    decided_at, self.SCHEMA_ID, self.SCHEMA_VERSION,
                ))
                existing = db.execute(
                    "SELECT * FROM czech_legal_ai_training_rights_decisions WHERE decision_id=?",
                    (decision_id,),
                ).fetchone()
            db.commit()
        return self._decode(existing) or {}

    def evaluate_batch(
        self,
        manifest_ids: Iterable[str],
        *,
        purpose: str = "commercial_ai_training",
        require_redistribution: bool = True,
        max_items: int = 10000,
    ) -> dict[str, Any]:
        if not 1 <= max_items <= 100000:
            raise ValueError("max_items must be between 1 and 100000")
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for manifest_id in manifest_ids:
            if len(seen) >= max_items:
                raise ValueError("batch exceeds max_items")
            if not isinstance(manifest_id, str) or not manifest_id.strip():
                raise CzechLegalAITrainingRightsGateError("manifest_ids must be non-empty strings")
            if manifest_id in seen:
                continue
            seen.add(manifest_id)
            results.append(self.evaluate(
                manifest_id, purpose=purpose,
                require_redistribution=require_redistribution,
            ))
        eligible = sum(item["decision"] == "eligible" for item in results)
        return {
            "schema_id": self.SCHEMA_ID,
            "schema_version": self.SCHEMA_VERSION,
            "purpose": purpose,
            "candidate_count": len(results),
            "eligible_count": eligible,
            "rejected_count": len(results) - eligible,
            "eligible_manifest_ids": [
                item["manifest_id"] for item in results if item["decision"] == "eligible"
            ],
            "decisions": results,
            "dataset_exported": False,
            "legal_rights_certified": False,
        }

    def get_decision(self, decision_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute(
                "SELECT * FROM czech_legal_ai_training_rights_decisions WHERE decision_id=?",
                (decision_id,),
            ).fetchone()
        return self._decode(row)

    def list_decisions(
        self, *, manifest_id: str | None = None, limit: int = 100, offset: int = 0
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000 or offset < 0:
            raise ValueError("limit must be 1..1000 and offset non-negative")
        if manifest_id is not None and (
            not isinstance(manifest_id, str) or not manifest_id.strip()
        ):
            raise ValueError("manifest_id must be a non-empty string")
        where = " WHERE manifest_id=?" if manifest_id is not None else ""
        params: list[Any] = [manifest_id] if manifest_id is not None else []
        params.extend((limit, offset))
        with self._lock, self._connect() as db:
            rows = db.execute(
                "SELECT * FROM czech_legal_ai_training_rights_decisions" + where
                + " ORDER BY decided_at, decision_id LIMIT ? OFFSET ?", params
            ).fetchall()
        return [self._decode(row) or {} for row in rows]

    def status(self) -> dict[str, Any]:
        with self._lock, self._connect() as db:
            row = db.execute("""
                SELECT COUNT(*) AS decision_count,
                       SUM(CASE WHEN decision='eligible' THEN 1 ELSE 0 END) AS eligible_count,
                       SUM(CASE WHEN decision='rejected' THEN 1 ELSE 0 END) AS rejected_count
                FROM czech_legal_ai_training_rights_decisions
            """).fetchone()
        return {
            "decision_count": row["decision_count"],
            "eligible_count": row["eligible_count"] or 0,
            "rejected_count": row["rejected_count"] or 0,
            "automatic_licence_interpretation": False,
            "dataset_export_enabled": False,
        }
