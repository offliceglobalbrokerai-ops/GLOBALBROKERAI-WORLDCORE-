"""Publisher public-key trust registry and Ed25519 package verification.

Only public keys are stored. Private-key custody remains with publishers.
This module verifies signatures over exact package bytes; it does not execute code.
"""
from __future__ import annotations

import base64
import hashlib
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

_IDENTIFIER = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)*$")
_KEY_ID = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


class PublisherTrustRegistry:
    """SQLite registry for publisher identities and versioned Ed25519 public keys."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._memory_db = (
            sqlite3.connect(":memory:", check_same_thread=False)
            if self.database_path == ":memory:" else None
        )
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = self._memory_db or sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _publisher_id(value: str) -> str:
        if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
            raise ValueError("publisher_id must be a lowercase identifier")
        return value

    @staticmethod
    def _key_id(value: str) -> str:
        if not isinstance(value, str) or not _KEY_ID.fullmatch(value):
            raise ValueError("key_id must be 1-128 safe characters")
        return value

    def _initialize(self) -> None:
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS plugin_publishers (
                publisher_id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS plugin_publisher_keys (
                publisher_id TEXT NOT NULL,
                key_id TEXT NOT NULL,
                algorithm TEXT NOT NULL CHECK (algorithm='Ed25519'),
                public_key_b64 TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('pending','active','revoked','retired')),
                created_by TEXT NOT NULL,
                created_at TEXT NOT NULL,
                activated_by TEXT,
                activated_at TEXT,
                revoked_by TEXT,
                revoked_at TEXT,
                PRIMARY KEY (publisher_id,key_id),
                FOREIGN KEY (publisher_id) REFERENCES plugin_publishers(publisher_id)
                    ON DELETE RESTRICT
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS plugin_publisher_trust_audit (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                publisher_id TEXT NOT NULL,
                key_id TEXT,
                action TEXT NOT NULL,
                actor_id TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            )""")

    def register_publisher(self, publisher_id: str, display_name: str, actor_id: str) -> dict[str, Any]:
        publisher_id = self._publisher_id(publisher_id)
        if not isinstance(display_name, str) or not display_name.strip() or len(display_name) > 200:
            raise ValueError("display_name must contain 1-200 characters")
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id is required")
        with self._connect() as db:
            db.execute("INSERT INTO plugin_publishers VALUES (?,?,?,?)",
                       (publisher_id, display_name.strip(), actor_id, self._now()))
            db.execute("INSERT INTO plugin_publisher_trust_audit "
                       "(publisher_id,action,actor_id,occurred_at) VALUES (?,?,?,?)",
                       (publisher_id, "publisher_registered", actor_id, self._now()))
        return self.get_publisher(publisher_id)  # type: ignore[return-value]

    def register_key(self, publisher_id: str, key_id: str, public_key_b64: str, actor_id: str) -> dict[str, Any]:
        publisher_id = self._publisher_id(publisher_id)
        key_id = self._key_id(key_id)
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id is required")
        try:
            raw = base64.b64decode(public_key_b64, validate=True)
            if len(raw) != 32:
                raise ValueError
            Ed25519PublicKey.from_public_bytes(raw)
        except (ValueError, TypeError) as exc:
            raise ValueError("public key must be a valid base64-encoded 32-byte Ed25519 key") from exc
        with self._connect() as db:
            if db.execute("SELECT 1 FROM plugin_publishers WHERE publisher_id=?", (publisher_id,)).fetchone() is None:
                raise KeyError("publisher not found")
            db.execute("INSERT INTO plugin_publisher_keys "
                       "(publisher_id,key_id,algorithm,public_key_b64,status,created_by,created_at) "
                       "VALUES (?,?, 'Ed25519', ?, 'pending', ?, ?)",
                       (publisher_id, key_id, public_key_b64, actor_id, self._now()))
            db.execute("INSERT INTO plugin_publisher_trust_audit "
                       "(publisher_id,key_id,action,actor_id,occurred_at) VALUES (?,?,?,?,?)",
                       (publisher_id, key_id, "key_registered_pending", actor_id, self._now()))
        return self.get_key(publisher_id, key_id)  # type: ignore[return-value]

    def activate_key(self, publisher_id: str, key_id: str, actor_id: str) -> dict[str, Any]:
        publisher_id, key_id = self._publisher_id(publisher_id), self._key_id(key_id)
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id is required")
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE plugin_publisher_keys SET status='active',activated_by=?,activated_at=? "
                "WHERE publisher_id=? AND key_id=? AND status='pending'",
                (actor_id, self._now(), publisher_id, key_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("only a pending key can be activated")
            db.execute("INSERT INTO plugin_publisher_trust_audit "
                       "(publisher_id,key_id,action,actor_id,occurred_at) VALUES (?,?,?,?,?)",
                       (publisher_id, key_id, "key_activated", actor_id, self._now()))
        return self.get_key(publisher_id, key_id)  # type: ignore[return-value]

    def revoke_key(self, publisher_id: str, key_id: str, actor_id: str) -> dict[str, Any]:
        publisher_id, key_id = self._publisher_id(publisher_id), self._key_id(key_id)
        if not isinstance(actor_id, str) or not actor_id.strip():
            raise ValueError("actor_id is required")
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE plugin_publisher_keys SET status='revoked',revoked_by=?,revoked_at=? "
                "WHERE publisher_id=? AND key_id=? AND status IN ('pending','active')",
                (actor_id, self._now(), publisher_id, key_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("key is missing or already revoked/retired")
            db.execute("INSERT INTO plugin_publisher_trust_audit "
                       "(publisher_id,key_id,action,actor_id,occurred_at) VALUES (?,?,?,?,?)",
                       (publisher_id, key_id, "key_revoked", actor_id, self._now()))
        return self.get_key(publisher_id, key_id)  # type: ignore[return-value]

    def get_publisher(self, publisher_id: str) -> dict[str, Any] | None:
        publisher_id = self._publisher_id(publisher_id)
        with self._connect() as db:
            row = db.execute("SELECT * FROM plugin_publishers WHERE publisher_id=?", (publisher_id,)).fetchone()
        return dict(row) if row else None

    def get_key(self, publisher_id: str, key_id: str) -> dict[str, Any] | None:
        publisher_id, key_id = self._publisher_id(publisher_id), self._key_id(key_id)
        with self._connect() as db:
            row = db.execute(
                "SELECT publisher_id,key_id,algorithm,public_key_b64,status,created_by,created_at,"
                "activated_by,activated_at,revoked_by,revoked_at FROM plugin_publisher_keys "
                "WHERE publisher_id=? AND key_id=?", (publisher_id, key_id)
            ).fetchone()
        return dict(row) if row else None

    def verify_package(self, publisher_id: str, key_id: str, package_bytes: bytes, signature_b64: str) -> dict[str, str]:
        publisher_id, key_id = self._publisher_id(publisher_id), self._key_id(key_id)
        if not isinstance(package_bytes, bytes) or not package_bytes:
            raise ValueError("package_bytes must be non-empty bytes")
        key = self.get_key(publisher_id, key_id)
        if key is None:
            raise PermissionError("publisher key is not trusted")
        if key["status"] != "active":
            raise PermissionError("publisher key is not active")
        try:
            if not isinstance(signature_b64, str) or not signature_b64:
                raise ValueError("signature must be a non-empty base64 string")
            signature = base64.b64decode(signature_b64, validate=True)
            if len(signature) != 64:
                raise ValueError("Ed25519 signatures must be exactly 64 bytes")
            public_key = Ed25519PublicKey.from_public_bytes(
                base64.b64decode(key["public_key_b64"], validate=True)
            )
            public_key.verify(signature, package_bytes)
        except (InvalidSignature, ValueError, TypeError) as exc:
            raise PermissionError("plugin package signature verification failed") from exc
        return {"publisher_id": publisher_id, "key_id": key_id,
                "algorithm": "Ed25519", "sha256": hashlib.sha256(package_bytes).hexdigest(),
                "verified_at": self._now()}

    def audit_history(self, publisher_id: str, limit: int = 100) -> list[dict[str, Any]]:
        publisher_id = self._publisher_id(publisher_id)
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute(
                "SELECT publisher_id,key_id,action,actor_id,occurred_at "
                "FROM plugin_publisher_trust_audit WHERE publisher_id=? ORDER BY event_id DESC LIMIT ?",
                (publisher_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]
