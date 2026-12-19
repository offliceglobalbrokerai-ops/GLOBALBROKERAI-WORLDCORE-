"""Provisioned worker-node identity with Ed25519 challenge authentication.

Node capabilities and permitted task types are administrator-provisioned;
workers cannot self-assert privilege. Authentication proves possession of a
provisioned private key, not host integrity or sandbox correctness.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


class WorkerNodeError(ValueError):
    """Invalid worker identity, challenge, or provisioning operation."""


_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


def _canonical(value: object) -> bytes:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise WorkerNodeError("worker identity data must be finite JSON") from exc


class WorkerNodeRegistry:
    """SQLite registry for provisioned workers and one-time signed challenges."""

    def __init__(self, database_path: str | Path, *,
                 clock=time.time, challenge_ttl_seconds: int = 60) -> None:
        if (isinstance(challenge_ttl_seconds, bool)
                or not isinstance(challenge_ttl_seconds, int)
                or not 5 <= challenge_ttl_seconds <= 300):
            raise ValueError("challenge_ttl_seconds must be between 5 and 300")
        self.database_path = str(database_path)
        self.clock = clock
        self.challenge_ttl_seconds = challenge_ttl_seconds
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout = 30000")
        if self.database_path != ":memory:":
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("PRAGMA synchronous = FULL")
        return db

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS worker_nodes (
                    worker_id TEXT PRIMARY KEY,
                    public_key BLOB NOT NULL,
                    capabilities TEXT NOT NULL,
                    allowed_task_types TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active','revoked')),
                    provisioned_at REAL NOT NULL,
                    authenticated_at REAL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS worker_challenges (
                    nonce TEXT PRIMARY KEY,
                    worker_id TEXT NOT NULL REFERENCES worker_nodes(worker_id),
                    issued_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    consumed_at REAL
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_worker_challenge_expiry ON worker_challenges(expires_at)")

    @staticmethod
    def _id(value: str, name: str) -> None:
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise WorkerNodeError(f"{name} must be a canonical identifier")

    @staticmethod
    def _string_set(values, name: str) -> tuple[str, ...]:
        if not isinstance(values, (tuple, list)) or not values:
            raise WorkerNodeError(f"{name} must be a non-empty list")
        if any(not isinstance(v, str) or not _ID.fullmatch(v) for v in values):
            raise WorkerNodeError(f"{name} contains an invalid identifier")
        result = tuple(sorted(set(values)))
        if len(result) != len(values):
            raise WorkerNodeError(f"{name} must not contain duplicates")
        return result

    def provision(self, *, worker_id: str, public_key: bytes,
                  capabilities: tuple[str, ...] | list[str],
                  allowed_task_types: tuple[str, ...] | list[str]) -> dict[str, Any]:
        self._id(worker_id, "worker_id")
        if not isinstance(public_key, bytes) or len(public_key) != 32:
            raise WorkerNodeError("Ed25519 public key must contain exactly 32 bytes")
        try:
            Ed25519PublicKey.from_public_bytes(public_key)
        except ValueError as exc:
            raise WorkerNodeError("invalid Ed25519 public key") from exc
        caps = self._string_set(capabilities, "capabilities")
        tasks = self._string_set(allowed_task_types, "allowed_task_types")
        now = float(self.clock())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT public_key FROM worker_nodes WHERE worker_id=?",
                                  (worker_id,)).fetchone()
            if existing is not None and bytes(existing["public_key"]) != public_key:
                raise WorkerNodeError("worker identity key replacement requires a separate rotation procedure")
            db.execute("""
                INSERT INTO worker_nodes
                (worker_id,public_key,capabilities,allowed_task_types,status,provisioned_at)
                VALUES (?,?,?,?, 'active',?)
                ON CONFLICT(worker_id) DO UPDATE SET
                    capabilities=excluded.capabilities,
                    allowed_task_types=excluded.allowed_task_types,
                    status='active'
            """, (worker_id, public_key, json.dumps(caps), json.dumps(tasks), now))
            db.commit()
        return self.get(worker_id)

    def issue_challenge(self, worker_id: str) -> dict[str, Any]:
        self._id(worker_id, "worker_id")
        now = float(self.clock())
        expires = now + self.challenge_ttl_seconds
        nonce = secrets.token_urlsafe(32)
        with closing(self._connect()) as db:
            row = db.execute("SELECT status FROM worker_nodes WHERE worker_id=?",
                             (worker_id,)).fetchone()
            if row is None or row["status"] != "active":
                raise WorkerNodeError("worker is not provisioned and active")
            db.execute("INSERT INTO worker_challenges(nonce,worker_id,issued_at,expires_at) VALUES (?,?,?,?)",
                       (nonce, worker_id, now, expires))
        body = {"schema_version": 1, "worker_id": worker_id,
                "nonce": nonce, "issued_at": now, "expires_at": expires}
        return {**body, "challenge_sha256": hashlib.sha256(_canonical(body)).hexdigest()}

    def authenticate(self, *, worker_id: str, nonce: str,
                     signature_b64: str) -> dict[str, Any]:
        self._id(worker_id, "worker_id")
        if not isinstance(nonce, str) or not re.fullmatch(r"[A-Za-z0-9_-]{32,128}", nonce):
            raise WorkerNodeError("challenge nonce is malformed")
        try:
            signature = base64.b64decode(signature_b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise WorkerNodeError("signature must be valid base64") from exc
        now = float(self.clock())
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("""
                SELECT c.*, n.public_key, n.capabilities, n.allowed_task_types, n.status
                FROM worker_challenges c JOIN worker_nodes n USING(worker_id)
                WHERE c.nonce=? AND c.worker_id=?
            """, (nonce, worker_id)).fetchone()
            if row is None or row["status"] != "active":
                raise WorkerNodeError("unknown or inactive worker challenge")
            if row["consumed_at"] is not None:
                raise WorkerNodeError("worker challenge was already consumed")
            if row["expires_at"] <= now:
                raise WorkerNodeError("worker challenge has expired")
            body = {"schema_version": 1, "worker_id": worker_id,
                    "nonce": nonce, "issued_at": row["issued_at"],
                    "expires_at": row["expires_at"]}
            try:
                Ed25519PublicKey.from_public_bytes(bytes(row["public_key"])).verify(
                    signature, _canonical(body)
                )
            except (InvalidSignature, ValueError) as exc:
                raise WorkerNodeError("worker signature is invalid") from exc
            cursor = db.execute("""
                UPDATE worker_challenges SET consumed_at=?
                WHERE nonce=? AND consumed_at IS NULL AND expires_at > ?
            """, (now, nonce, now))
            if cursor.rowcount != 1:
                raise WorkerNodeError("worker challenge was concurrently consumed")
            db.execute("UPDATE worker_nodes SET authenticated_at=? WHERE worker_id=?",
                       (now, worker_id))
            db.commit()
        return {
            "authenticated": True, "worker_id": worker_id,
            "capabilities": tuple(json.loads(row["capabilities"])),
            "allowed_task_types": tuple(json.loads(row["allowed_task_types"])),
            "authenticated_at": now,
            "identity_key_sha256": hashlib.sha256(bytes(row["public_key"])).hexdigest(),
        }

    def revoke(self, worker_id: str) -> bool:
        self._id(worker_id, "worker_id")
        with closing(self._connect()) as db:
            cursor = db.execute("UPDATE worker_nodes SET status='revoked' WHERE worker_id=? AND status='active'",
                                (worker_id,))
        return cursor.rowcount == 1

    def get(self, worker_id: str) -> dict[str, Any]:
        self._id(worker_id, "worker_id")
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM worker_nodes WHERE worker_id=?",
                             (worker_id,)).fetchone()
        if row is None:
            raise WorkerNodeError("unknown worker")
        return {
            "worker_id": row["worker_id"], "status": row["status"],
            "capabilities": tuple(json.loads(row["capabilities"])),
            "allowed_task_types": tuple(json.loads(row["allowed_task_types"])),
            "identity_key_sha256": hashlib.sha256(bytes(row["public_key"])).hexdigest(),
            "provisioned_at": row["provisioned_at"],
            "authenticated_at": row["authenticated_at"],
        }
