"""SQLite persistence for accounts, sessions and one-time account tokens."""
from __future__ import annotations
import sqlite3
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

from worldcore.schema_migrations import run_migrations


class AuthStore:
    def __init__(self, database_path: str | Path = "data/worldcore.db") -> None:
        self.database_path = str(database_path)
        self._lock = RLock()
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def _initialize(self) -> None:
        with self._lock, self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    user_id TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    display_name TEXT NOT NULL, password_hash TEXT NOT NULL,
                    email_verified INTEGER NOT NULL DEFAULT 0 CHECK(email_verified IN (0,1)),
                    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0,1)),
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS auth_sessions (
                    session_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE, expires_at INTEGER NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')), revoked_at TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id);
                CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry ON auth_sessions(expires_at);
                CREATE TABLE IF NOT EXISTS auth_one_time_tokens (
                    token_id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    purpose TEXT NOT NULL CHECK(purpose IN ('email_verification','password_reset')),
                    token_hash TEXT NOT NULL UNIQUE, expires_at INTEGER NOT NULL, consumed_at TEXT,
                    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE INDEX IF NOT EXISTS idx_auth_tokens_user_purpose ON auth_one_time_tokens(user_id,purpose);
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS auth_mfa_accounts (
                    user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
                    encrypted_secret BLOB,
                    pending_secret BLOB,
                    pending_expires_at INTEGER,
                    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
                    last_totp_step INTEGER NOT NULL DEFAULT -1,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                )
            """)
        run_migrations(self.database_path)

    def create_user(self, *, email: str, display_name: str, password_hash: str) -> dict[str, Any]:
        uid = str(uuid4())
        with self._lock, self._connect() as db:
            try:
                db.execute("INSERT INTO users(user_id,email,display_name,password_hash) VALUES(?,?,?,?)",
                           (uid,email,display_name,password_hash))
            except sqlite3.IntegrityError as exc:
                raise ValueError("An account with this email already exists") from exc
            row = db.execute("SELECT user_id,email,display_name,email_verified,is_active,created_at,updated_at FROM users WHERE user_id=?",(uid,)).fetchone()
        return dict(row)

    def get_user(self, user_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row=db.execute("SELECT user_id,email,display_name,email_verified,is_active,created_at,updated_at FROM users WHERE user_id=?",(user_id,)).fetchone()
        return dict(row) if row else None

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row=db.execute("SELECT * FROM users WHERE email=? COLLATE NOCASE",(email,)).fetchone()
        return dict(row) if row else None

    def update_profile(self, user_id: str, *, display_name: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            cur=db.execute("UPDATE users SET display_name=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=? AND is_active=1",(display_name,user_id))
            if cur.rowcount != 1: return None
            row=db.execute("SELECT user_id,email,display_name,email_verified,is_active,created_at,updated_at FROM users WHERE user_id=?",(user_id,)).fetchone()
        return dict(row)

    def set_email_verified(self, user_id: str) -> bool:
        with self._lock, self._connect() as db:
            cur=db.execute("UPDATE users SET email_verified=1,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=? AND is_active=1",(user_id,))
        return cur.rowcount == 1

    def update_password_hash(self, user_id: str, password_hash: str) -> bool:
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur=db.execute("UPDATE users SET password_hash=?,updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=? AND is_active=1",(password_hash,user_id))
            if cur.rowcount:
                db.execute("UPDATE auth_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=? AND revoked_at IS NULL",(user_id,))
        return cur.rowcount == 1

    def create_session(
        self, *, user_id: str, token_hash: str, expires_at: int,
        mfa_verified: bool = False,
    ) -> str:
        sid=str(uuid4())
        with self._lock, self._connect() as db:
            db.execute(
                "INSERT INTO auth_sessions(session_id,user_id,token_hash,expires_at,mfa_verified) "
                "VALUES(?,?,?,?,?)",
                (sid, user_id, token_hash, expires_at, int(mfa_verified)),
            )
        return sid

    def mark_session_mfa_verified(self, token_hash: str) -> bool:
        with self._lock, self._connect() as db:
            cur = db.execute(
                "UPDATE auth_sessions SET mfa_verified=1 "
                "WHERE token_hash=? AND revoked_at IS NULL "
                "AND expires_at>CAST(strftime('%s','now') AS INTEGER)",
                (token_hash,),
            )
        return cur.rowcount == 1

    def get_session_user(self, token_hash: str, now: int) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row=db.execute("""SELECT u.user_id,u.email,u.display_name,u.email_verified,u.is_active,
                       u.created_at,u.updated_at,
                       COALESCE(m.enabled,0) AS mfa_enabled,
                       s.mfa_verified AS mfa_verified
                FROM auth_sessions s JOIN users u ON u.user_id=s.user_id
                LEFT JOIN auth_mfa_accounts m ON m.user_id=u.user_id
                WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>? AND u.is_active=1""",(token_hash,now)).fetchone()
        return dict(row) if row else None

    def revoke_session(self, token_hash: str) -> bool:
        with self._lock, self._connect() as db:
            cur=db.execute("UPDATE auth_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE token_hash=? AND revoked_at IS NULL",(token_hash,))
        return cur.rowcount == 1

    def list_user_sessions(self, user_id: str) -> list[dict[str, Any]]:
        """Return a user's session inventory without exposing bearer-token material."""
        with self._lock, self._connect() as db:
            rows = db.execute(
                """SELECT session_id, created_at, expires_at, revoked_at, mfa_verified
                   FROM auth_sessions WHERE user_id=?
                   ORDER BY created_at DESC, session_id DESC""",
                (user_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def session_belongs_to_token(
        self, user_id: str, token_hash: str, session_id: str
    ) -> bool:
        with self._lock, self._connect() as db:
            row = db.execute(
                """SELECT 1 FROM auth_sessions
                   WHERE user_id=? AND token_hash=? AND session_id=?
                   AND revoked_at IS NULL
                   AND expires_at>CAST(strftime('%s','now') AS INTEGER)""",
                (user_id, token_hash, session_id),
            ).fetchone()
        return row is not None

    def revoke_user_session(self, user_id: str, session_id: str) -> bool:
        """Revoke one session only when it belongs to the authenticated user."""
        with self._lock, self._connect() as db:
            cur = db.execute(
                """UPDATE auth_sessions
                   SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                   WHERE user_id=? AND session_id=? AND revoked_at IS NULL""",
                (user_id, session_id),
            )
        return cur.rowcount == 1

    def revoke_user_sessions(self, user_id: str) -> int:
        with self._lock, self._connect() as db:
            cur=db.execute("UPDATE auth_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=? AND revoked_at IS NULL",(user_id,))
        return cur.rowcount

    def create_one_time_token(self, *, user_id: str, purpose: str, token_hash: str, expires_at: int) -> None:
        if purpose not in {"email_verification","password_reset"}: raise ValueError("Unsupported one-time token purpose")
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("UPDATE auth_one_time_tokens SET consumed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE user_id=? AND purpose=? AND consumed_at IS NULL",(user_id,purpose))
            db.execute("INSERT INTO auth_one_time_tokens(token_id,user_id,purpose,token_hash,expires_at) VALUES(?,?,?,?,?)",(str(uuid4()),user_id,purpose,token_hash,expires_at))

    def consume_one_time_token(self, *, token_hash: str, purpose: str, now: int) -> str | None:
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT token_id,user_id FROM auth_one_time_tokens WHERE token_hash=? AND purpose=? AND consumed_at IS NULL AND expires_at>?",(token_hash,purpose,now)).fetchone()
            if row is None: return None
            cur=db.execute("UPDATE auth_one_time_tokens SET consumed_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') WHERE token_id=? AND consumed_at IS NULL",(row["token_id"],))
            return row["user_id"] if cur.rowcount == 1 else None
