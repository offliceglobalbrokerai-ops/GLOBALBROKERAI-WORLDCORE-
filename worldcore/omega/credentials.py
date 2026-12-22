"""Durable per-agent IPC credential lifecycle with restrictive local storage."""
from __future__ import annotations

import os
import re
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path
from threading import RLock
from typing import Callable

_AGENT_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


class CredentialStoreError(RuntimeError):
    """Raised when OMEGA cannot safely manage an agent credential."""


class AgentCredentialStore:
    """Persist random per-agent HMAC keys in a private SQLite database.

    The database is protected by filesystem ownership/mode, not encrypted at rest.
    Use device/disk encryption and keep backups in a separate trusted domain.
    """

    def __init__(
        self,
        database: str | Path,
        *,
        audit: Callable[[str, dict[str, object]], None] | None = None,
    ) -> None:
        requested_path = Path(database).expanduser()
        if requested_path.is_symlink():
            raise CredentialStoreError("credential database must not be a symlink")
        self.path = requested_path.resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.path.parent, 0o700)
        parent = self.path.parent.stat()
        if parent.st_uid != os.getuid() or parent.st_mode & 0o077:
            raise CredentialStoreError("credential directory must be owned by this user and mode 0700")
        self._audit = audit
        self._lock = RLock()
        with closing(self._connect()) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS agent_credentials (
                    agent_id TEXT PRIMARY KEY,
                    credential BLOB NOT NULL,
                    generation INTEGER NOT NULL CHECK(generation > 0),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
        os.chmod(self.path, 0o600)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        connection.execute("PRAGMA busy_timeout=15000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def _validate_agent(self, agent_id: str) -> None:
        if not isinstance(agent_id, str) or not _AGENT_ID.fullmatch(agent_id):
            raise ValueError("invalid agent identity")

    def _record(self, event: str, agent_id: str, generation: int | None = None) -> None:
        if self._audit is not None:
            payload: dict[str, object] = {
                "authority": "OMEGA-OMNISHIELD-GENESIS",
                "agent_id": agent_id,
            }
            if generation is not None:
                payload["generation"] = generation
            self._audit(event, payload)

    def issue(self, agent_id: str) -> bytes:
        self._validate_agent(agent_id)
        credential = secrets.token_bytes(32)
        with self._lock, closing(self._connect()) as connection:
            self._record("agent.credential.issue", agent_id, 1)
            try:
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "INSERT INTO agent_credentials(agent_id, credential, generation) VALUES (?, ?, 1)",
                    (agent_id, credential),
                )
                connection.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                connection.execute("ROLLBACK")
                raise CredentialStoreError("agent credential already exists") from exc
            except Exception:
                connection.execute("ROLLBACK")
                raise
            os.chmod(self.path, 0o600)
        return credential

    def rotate(self, agent_id: str) -> bytes:
        self._validate_agent(agent_id)
        credential = secrets.token_bytes(32)
        with self._lock, closing(self._connect()) as connection:
            self._record("agent.credential.rotate", agent_id)
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    "SELECT generation FROM agent_credentials WHERE agent_id=?", (agent_id,)
                ).fetchone()
                if row is None:
                    raise CredentialStoreError("agent credential does not exist")
                connection.execute(
                    "UPDATE agent_credentials SET credential=?, generation=? WHERE agent_id=?",
                    (credential, row[0] + 1, agent_id),
                )
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
            os.chmod(self.path, 0o600)
        return credential

    def get(self, agent_id: str) -> bytes:
        self._validate_agent(agent_id)
        with self._lock, closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT credential FROM agent_credentials WHERE agent_id=?", (agent_id,)
            ).fetchone()
        if row is None:
            raise CredentialStoreError("agent credential does not exist")
        credential = bytes(row[0])
        if len(credential) < 32:
            raise CredentialStoreError("stored agent credential is invalid")
        return credential

    def generation(self, agent_id: str) -> int:
        self._validate_agent(agent_id)
        with self._lock, closing(self._connect()) as connection:
            row = connection.execute(
                "SELECT generation FROM agent_credentials WHERE agent_id=?", (agent_id,)
            ).fetchone()
        if row is None:
            raise CredentialStoreError("agent credential does not exist")
        return int(row[0])

    def revoke(self, agent_id: str) -> None:
        self._validate_agent(agent_id)
        with self._lock, closing(self._connect()) as connection:
            self._record("agent.credential.revoke", agent_id)
            connection.execute("BEGIN IMMEDIATE")
            try:
                cursor = connection.execute(
                    "DELETE FROM agent_credentials WHERE agent_id=?", (agent_id,)
                )
                if cursor.rowcount != 1:
                    raise CredentialStoreError("agent credential does not exist")
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise
