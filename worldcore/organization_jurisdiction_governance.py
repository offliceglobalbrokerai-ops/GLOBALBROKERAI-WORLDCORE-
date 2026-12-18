"""Tenant-isolated organization jurisdiction rule proposals and two-person review."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from .jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry


class OrganizationJurisdictionGovernance:
    """Append-only proposals partitioned by organization ID.

    Authentication and organization membership checks belong to the API boundary.
    This repository still requires organization_id on every read and mutation so
    a proposal identifier alone can never cross a tenant boundary.
    """

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS organization_jurisdiction_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL,
                    proposer TEXT NOT NULL,
                    rule_json TEXT NOT NULL,
                    rule_hash TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','approved','rejected')),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(organization_id, rule_hash, proposer)
                );
                CREATE INDEX IF NOT EXISTS idx_org_jurisdiction_proposals
                    ON organization_jurisdiction_proposals(organization_id, created_at);
                CREATE TABLE IF NOT EXISTS organization_jurisdiction_approvals (
                    approval_id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL,
                    proposal_id TEXT NOT NULL REFERENCES organization_jurisdiction_proposals(proposal_id),
                    approver TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(decision IN ('approve','reject')),
                    comment TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    UNIQUE(proposal_id, approver)
                );
                CREATE TABLE IF NOT EXISTS organization_jurisdiction_audit_outbox (
                    audit_event_id TEXT PRIMARY KEY,
                    organization_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _identity(value: str, field: str) -> str:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 200:
            raise ValueError(f"{field} must contain 1 to 200 characters")
        return value.strip()

    @staticmethod
    def _queue(db: sqlite3.Connection, organization_id: str, event_type: str,
               payload: dict[str, Any]) -> None:
        db.execute(
            """INSERT INTO organization_jurisdiction_audit_outbox
               (audit_event_id,organization_id,event_type,payload_json) VALUES (?,?,?,?)""",
            (str(uuid4()), organization_id, event_type,
             json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)),
        )

    @staticmethod
    def _decode(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        result = dict(row)
        result["rule"] = json.loads(result.pop("rule_json"))
        return result

    def propose(self, organization_id: str, rule: JurisdictionRule, *, proposer: str) -> dict[str, Any]:
        organization_id = self._identity(organization_id, "organization_id")
        proposer = self._identity(proposer, "proposer")
        validated = JurisdictionRuleRegistry._validate(rule)
        encoded = json.dumps(asdict(validated), sort_keys=True, separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        proposal_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute(
                """INSERT INTO organization_jurisdiction_proposals
                   (proposal_id,organization_id,proposer,rule_json,rule_hash)
                   VALUES (?,?,?,?,?)""",
                (proposal_id, organization_id, proposer, encoded, digest),
            )
            self._queue(db, organization_id, "organization_jurisdiction.proposed", {
                "organization_id": organization_id, "proposal_id": proposal_id,
                "actor_id": proposer, "rule_hash": digest,
            })
            row = db.execute(
                "SELECT * FROM organization_jurisdiction_proposals WHERE proposal_id=?",
                (proposal_id,),
            ).fetchone()
        return self._decode(row) or {}

    def get(self, organization_id: str, proposal_id: str) -> dict[str, Any] | None:
        organization_id = self._identity(organization_id, "organization_id")
        with self._lock, self._connect() as db:
            row = db.execute(
                """SELECT * FROM organization_jurisdiction_proposals
                   WHERE organization_id=? AND proposal_id=?""",
                (organization_id, proposal_id),
            ).fetchone()
            if row is None:
                return None
            approvals = db.execute(
                """SELECT approver,decision,comment,created_at
                   FROM organization_jurisdiction_approvals
                   WHERE organization_id=? AND proposal_id=? ORDER BY created_at,approval_id""",
                (organization_id, proposal_id),
            ).fetchall()
        return {**(self._decode(row) or {}), "approvals": [dict(item) for item in approvals]}

    def approve(self, organization_id: str, proposal_id: str, *, approver: str,
                decision: str = "approve", comment: str | None = None) -> dict[str, Any]:
        organization_id = self._identity(organization_id, "organization_id")
        approver = self._identity(approver, "approver")
        if decision not in {"approve", "reject"}:
            raise ValueError("decision must be approve or reject")
        if comment is not None and len(comment) > 2000:
            raise ValueError("comment too long")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            proposal = db.execute(
                """SELECT * FROM organization_jurisdiction_proposals
                   WHERE organization_id=? AND proposal_id=?""",
                (organization_id, proposal_id),
            ).fetchone()
            if proposal is None:
                db.rollback()
                raise KeyError("proposal not found")
            if proposal["status"] != "pending":
                db.rollback()
                raise ValueError("proposal is no longer pending")
            if approver == proposal["proposer"]:
                db.rollback()
                raise ValueError("proposer cannot approve their own proposal")
            db.execute(
                """INSERT INTO organization_jurisdiction_approvals
                   (approval_id,organization_id,proposal_id,approver,decision,comment)
                   VALUES (?,?,?,?,?,?)""",
                (str(uuid4()), organization_id, proposal_id, approver, decision, comment),
            )
            count = db.execute(
                """SELECT COUNT(*) AS n FROM organization_jurisdiction_approvals
                   WHERE organization_id=? AND proposal_id=? AND decision='approve'""",
                (organization_id, proposal_id),
            ).fetchone()["n"]
            status = "rejected" if decision == "reject" else ("approved" if count >= 2 else "pending")
            db.execute(
                "UPDATE organization_jurisdiction_proposals SET status=? WHERE proposal_id=? AND organization_id=?",
                (status, proposal_id, organization_id),
            )
            self._queue(db, organization_id, "organization_jurisdiction.review_decided", {
                "organization_id": organization_id, "proposal_id": proposal_id,
                "actor_id": approver, "decision": decision,
                "approval_count": count, "resulting_status": status,
                "rule_hash": proposal["rule_hash"],
            })
            row = db.execute(
                """SELECT * FROM organization_jurisdiction_proposals
                   WHERE organization_id=? AND proposal_id=?""",
                (organization_id, proposal_id),
            ).fetchone()
            db.commit()
        return {**(self._decode(row) or {}), "approval_count": count}
