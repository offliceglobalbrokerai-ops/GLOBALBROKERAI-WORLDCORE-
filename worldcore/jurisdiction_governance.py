"""Two-person approval workflow with a durable audit outbox.

The outbox makes governance mutations auditable without coupling the workflow to a
specific audit transport. Dispatch is at-least-once: consumers should deduplicate
using audit_event_id. This module is not an identity provider or legal authority.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from threading import RLock
from typing import Any, Callable
from uuid import uuid4

from .jurisdiction_rules import JurisdictionRule, JurisdictionRuleRegistry


class JurisdictionRuleGovernance:
    """Append-only proposal and distinct-reviewer approval ledger."""

    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        self._memory_connection = None
        if self.database_path == ":memory:":
            self._memory_connection = sqlite3.connect(":memory:", timeout=10)
            self._memory_connection.row_factory = sqlite3.Row
        else:
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_rule_proposals (
                proposal_id TEXT PRIMARY KEY, proposer TEXT NOT NULL, rule_json TEXT NOT NULL,
                rule_hash TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                UNIQUE(rule_hash, proposer))""")
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_rule_approvals (
                approval_id TEXT PRIMARY KEY, proposal_id TEXT NOT NULL,
                approver TEXT NOT NULL, decision TEXT NOT NULL CHECK(decision IN ('approve','reject')),
                comment TEXT, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                UNIQUE(proposal_id, approver),
                FOREIGN KEY(proposal_id) REFERENCES jurisdiction_rule_proposals(proposal_id))""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_rule_approvals_proposal
                ON jurisdiction_rule_approvals(proposal_id, decision)""")
            db.execute("""CREATE TABLE IF NOT EXISTS jurisdiction_rule_audit_outbox (
                audit_event_id TEXT PRIMARY KEY, event_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                delivered_at TEXT)""")
            db.execute("""CREATE INDEX IF NOT EXISTS idx_rule_audit_outbox_pending
                ON jurisdiction_rule_audit_outbox(delivered_at, created_at)""")

    def _connect(self):
        if self._memory_connection is not None:
            return self._memory_connection
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _identity(value: str, field: str) -> str:
        if not isinstance(value, str):
            raise ValueError(f"{field} must be a stable identity string")
        value = value.strip()
        if not value or len(value) > 200:
            raise ValueError(f"{field} must contain 1 to 200 characters")
        return value

    @staticmethod
    def _queue_audit(db: sqlite3.Connection, event_type: str,
                     payload: dict[str, Any]) -> None:
        db.execute(
            """INSERT INTO jurisdiction_rule_audit_outbox
               (audit_event_id,event_type,payload_json) VALUES (?,?,?)""",
            (str(uuid4()), event_type,
             json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)),
        )

    def propose(self, rule: JurisdictionRule, *, proposer: str) -> dict[str, Any]:
        proposer = self._identity(proposer, "proposer")
        validated = JurisdictionRuleRegistry._validate(rule)
        encoded = json.dumps(asdict(validated), sort_keys=True,
                             separators=(",", ":"), allow_nan=False)
        digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        proposal_id = str(uuid4())
        with self._lock, self._connect() as db:
            db.execute("""INSERT INTO jurisdiction_rule_proposals
                (proposal_id,proposer,rule_json,rule_hash) VALUES (?,?,?,?)""",
                (proposal_id, proposer, encoded, digest))
            self._queue_audit(db, "jurisdiction_rule.proposed", {
                "proposal_id": proposal_id, "actor_id": proposer, "rule_hash": digest,
                "country_code": validated.country_code,
                "jurisdiction_code": validated.jurisdiction_code,
                "rule_type": validated.rule_type, "rule_id": validated.rule_id,
                "version": validated.version,
            })
            row = db.execute("SELECT * FROM jurisdiction_rule_proposals WHERE proposal_id=?",
                             (proposal_id,)).fetchone()
        return self._decode_proposal(row)

    @staticmethod
    def _decode_proposal(row):
        result = dict(row)
        result["rule"] = json.loads(result.pop("rule_json"))
        return result

    def approve(self, proposal_id: str, *, approver: str, decision: str = "approve",
                comment: str | None = None) -> dict[str, Any]:
        approver = self._identity(approver, "approver")
        if decision not in {"approve", "reject"}:
            raise ValueError("decision must be approve or reject")
        if comment is not None and len(comment) > 2000:
            raise ValueError("comment too long")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            proposal = db.execute(
                "SELECT * FROM jurisdiction_rule_proposals WHERE proposal_id=?",
                (proposal_id,)).fetchone()
            if proposal is None:
                db.rollback()
                raise KeyError("proposal not found")
            if proposal["status"] != "pending":
                db.rollback()
                raise ValueError("proposal is no longer pending")
            if approver == proposal["proposer"]:
                db.rollback()
                raise ValueError("proposer cannot approve their own proposal")
            db.execute("""INSERT INTO jurisdiction_rule_approvals
                (approval_id,proposal_id,approver,decision,comment) VALUES (?,?,?,?,?)""",
                (str(uuid4()), proposal_id, approver, decision, comment))
            if decision == "reject":
                db.execute("UPDATE jurisdiction_rule_proposals SET status='rejected' WHERE proposal_id=?",
                           (proposal_id,))
            count = db.execute("""SELECT COUNT(*) AS n FROM jurisdiction_rule_approvals
                WHERE proposal_id=? AND decision='approve'""", (proposal_id,)).fetchone()["n"]
            if decision == "approve" and count >= 2:
                db.execute("UPDATE jurisdiction_rule_proposals SET status='approved' WHERE proposal_id=?",
                           (proposal_id,))
            row = db.execute("SELECT * FROM jurisdiction_rule_proposals WHERE proposal_id=?",
                             (proposal_id,)).fetchone()
            self._queue_audit(db, "jurisdiction_rule.review_decided", {
                "proposal_id": proposal_id, "actor_id": approver, "decision": decision,
                "comment": comment, "approval_count": count, "resulting_status": row["status"],
                "rule_hash": proposal["rule_hash"],
            })
            db.commit()
        return {**self._decode_proposal(row), "approval_count": count}

    def pending_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._lock, self._connect() as db:
            rows = db.execute("""SELECT * FROM jurisdiction_rule_audit_outbox
                WHERE delivered_at IS NULL ORDER BY created_at,audit_event_id LIMIT ?""",
                (limit,)).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])}
                for row in rows]

    def dispatch_audit_events(self, recorder: Callable[[str, dict[str, Any]], None],
                              limit: int = 100) -> dict[str, int]:
        """Forward pending events to the shared audit journal, retaining failures.

        Delivery is at-least-once. The recorder should persist audit_event_id for
        deduplication; an interrupted dispatch may replay the last event.
        """
        events = self.pending_audit_events(limit)
        delivered = 0
        for event in events:
            payload = {**event["payload"], "audit_event_id": event["audit_event_id"]}
            recorder(event["event_type"], payload)
            with self._lock, self._connect() as db:
                db.execute("""UPDATE jurisdiction_rule_audit_outbox SET delivered_at=
                    strftime('%Y-%m-%dT%H:%M:%fZ','now')
                    WHERE audit_event_id=? AND delivered_at IS NULL""",
                    (event["audit_event_id"],))
            delivered += 1
        return {"delivered": delivered, "remaining": len(self.pending_audit_events(limit))}

    def get(self, proposal_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM jurisdiction_rule_proposals WHERE proposal_id=?",
                             (proposal_id,)).fetchone()
            approvals = db.execute("""SELECT approver,decision,comment,created_at
                FROM jurisdiction_rule_approvals WHERE proposal_id=? ORDER BY created_at,approval_id""",
                (proposal_id,)).fetchall()
        if row is None:
            return None
        return {**self._decode_proposal(row), "approvals": [dict(x) for x in approvals]}

    def status(self) -> dict[str, int]:
        with self._lock, self._connect() as db:
            rows = db.execute("SELECT status,COUNT(*) AS n FROM jurisdiction_rule_proposals GROUP BY status").fetchall()
            pending_audit = db.execute("""SELECT COUNT(*) AS n FROM jurisdiction_rule_audit_outbox
                WHERE delivered_at IS NULL""").fetchone()["n"]
        counts = {row["status"]: row["n"] for row in rows}
        return {"pending": counts.get("pending", 0), "approved": counts.get("approved", 0),
                "rejected": counts.get("rejected", 0), "pending_audit_events": pending_audit}
