"""Local-first TOTP MFA with encrypted secrets and one-time recovery codes.

The encryption key is supplied out-of-band via WORLDCORE_MFA_ENCRYPTION_KEY
as URL-safe base64 encoding of exactly 32 random bytes.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import sqlite3
import struct
import time
from pathlib import Path
from urllib.parse import quote

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from worldcore.auth.tokens import new_secret, token_digest


class MFAConfigurationError(RuntimeError):
    """MFA cannot be used because its encryption key is missing or invalid."""


class MFAManager:
    """Persistent RFC 6238 TOTP enrollment, challenge and recovery lifecycle."""

    def __init__(self, database_path: str | Path, *, issuer: str = "GLOBALBROKERAI") -> None:
        self.database_path = str(database_path)
        self.issuer = issuer
        if self.database_path != ":memory:":
            Path(self.database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS auth_mfa_accounts (
                    user_id TEXT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
                    encrypted_secret BLOB,
                    pending_secret BLOB,
                    pending_expires_at INTEGER,
                    enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1)),
                    last_totp_step INTEGER NOT NULL DEFAULT -1,
                    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                );
                CREATE TABLE IF NOT EXISTS auth_mfa_challenges (
                    challenge_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    token_hash TEXT NOT NULL UNIQUE,
                    expires_at INTEGER NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    consumed_at INTEGER
                );
                CREATE INDEX IF NOT EXISTS idx_mfa_challenges_user
                    ON auth_mfa_challenges(user_id, expires_at);
                CREATE TABLE IF NOT EXISTS auth_mfa_recovery_codes (
                    recovery_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
                    salt BLOB NOT NULL,
                    code_hash BLOB NOT NULL,
                    consumed_at INTEGER
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(auth_sessions)")}
            if "mfa_verified" not in columns:
                db.execute(
                    "ALTER TABLE auth_sessions ADD COLUMN mfa_verified INTEGER NOT NULL DEFAULT 0"
                )

    @staticmethod
    def _key() -> bytes:
        raw = os.environ.get("WORLDCORE_MFA_ENCRYPTION_KEY", "").strip()
        if not raw:
            raise MFAConfigurationError("WORLDCORE_MFA_ENCRYPTION_KEY is required for MFA")
        try:
            key = base64.b64decode(
                raw + "=" * (-len(raw) % 4), altchars=b"-_", validate=True
            )
        except (ValueError, TypeError) as exc:
            raise MFAConfigurationError("MFA encryption key must be URL-safe base64") from exc
        if len(key) != 32:
            raise MFAConfigurationError("MFA encryption key must decode to exactly 32 bytes")
        return key

    @classmethod
    def _encrypt(cls, plaintext: bytes) -> bytes:
        nonce = secrets.token_bytes(12)
        return nonce + AESGCM(cls._key()).encrypt(nonce, plaintext, b"worldcore-mfa-v1")

    @classmethod
    def _decrypt(cls, ciphertext: bytes) -> bytes:
        if len(ciphertext) < 29:
            raise MFAConfigurationError("Stored MFA secret is invalid")
        try:
            return AESGCM(cls._key()).decrypt(
                ciphertext[:12], ciphertext[12:], b"worldcore-mfa-v1"
            )
        except Exception as exc:
            raise MFAConfigurationError("Stored MFA secret failed authentication") from exc

    @staticmethod
    def _totp(secret: bytes, step: int) -> str:
        digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        number = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
        return f"{number % 1_000_000:06d}"

    @classmethod
    def _matching_step(cls, secret: bytes, code: str, now: int | None = None) -> int | None:
        if not isinstance(code, str) or len(code) != 6 or not code.isdigit():
            return None
        current = int(time.time()) if now is None else int(now)
        step = current // 30
        for candidate in (step - 1, step, step + 1):
            if candidate >= 0 and hmac.compare_digest(cls._totp(secret, candidate), code):
                return candidate
        return None

    @staticmethod
    def _new_recovery_codes() -> tuple[list[str], list[tuple[str, bytes, bytes]]]:
        display: list[str] = []
        stored: list[tuple[str, bytes, bytes]] = []
        for _ in range(10):
            raw = secrets.token_hex(8).upper()
            code = f"{raw[:4]}-{raw[4:8]}-{raw[8:12]}-{raw[12:]}"
            salt = secrets.token_bytes(16)
            digest = hashlib.pbkdf2_hmac("sha256", code.encode(), salt, 200_000)
            display.append(code)
            stored.append((secrets.token_hex(16), salt, digest))
        return display, stored

    def is_enabled(self, user_id: str) -> bool:
        with self._connect() as db:
            row = db.execute(
                "SELECT enabled FROM auth_mfa_accounts WHERE user_id=?", (user_id,)
            ).fetchone()
        return bool(row and row["enabled"])

    def status(self, user_id: str) -> dict[str, bool]:
        return {"enabled": self.is_enabled(user_id), "required": False}

    def begin_enrollment(self, user_id: str, email: str, *, now: int | None = None) -> dict[str, str]:
        secret = secrets.token_bytes(20)
        encoded = base64.b32encode(secret).decode("ascii").rstrip("=")
        encrypted = self._encrypt(secret)
        current = int(time.time()) if now is None else int(now)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT enabled FROM auth_mfa_accounts WHERE user_id=?", (user_id,)
            ).fetchone()
            if row and row["enabled"]:
                raise ValueError("MFA is already enabled")
            db.execute("""
                INSERT INTO auth_mfa_accounts(user_id,pending_secret,pending_expires_at,enabled)
                VALUES(?,?,?,0)
                ON CONFLICT(user_id) DO UPDATE SET
                    pending_secret=excluded.pending_secret,
                    pending_expires_at=excluded.pending_expires_at,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
            """, (user_id, encrypted, current + 600))
        label = quote(f"{self.issuer}:{email}", safe="")
        issuer = quote(self.issuer, safe="")
        uri = (
            f"otpauth://totp/{label}?secret={encoded}&issuer={issuer}"
            "&algorithm=SHA1&digits=6&period=30"
        )
        return {"secret": encoded, "provisioning_uri": uri}

    def confirm_enrollment(
        self, user_id: str, code: str, *, now: int | None = None
    ) -> list[str]:
        current = int(time.time()) if now is None else int(now)
        with self._connect() as db:
            row = db.execute(
                "SELECT pending_secret,pending_expires_at,enabled "
                "FROM auth_mfa_accounts WHERE user_id=?", (user_id,)
            ).fetchone()
        if row is None or row["enabled"] or not row["pending_secret"]:
            raise ValueError("No pending MFA enrollment")
        if int(row["pending_expires_at"] or 0) <= current:
            raise ValueError("MFA enrollment has expired")
        secret = self._decrypt(bytes(row["pending_secret"]))
        matched = self._matching_step(secret, code, current)
        if matched is None:
            raise ValueError("Invalid authenticator code")
        display, stored = self._new_recovery_codes()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""
                UPDATE auth_mfa_accounts
                SET encrypted_secret=pending_secret,pending_secret=NULL,
                    pending_expires_at=NULL,enabled=1,last_totp_step=?,
                    updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
                WHERE user_id=? AND enabled=0 AND pending_secret IS NOT NULL
            """, (matched, user_id))
            if db.total_changes < 1:
                raise ValueError("MFA enrollment changed; start again")
            db.execute("DELETE FROM auth_mfa_recovery_codes WHERE user_id=?", (user_id,))
            db.executemany(
                "INSERT INTO auth_mfa_recovery_codes(recovery_id,user_id,salt,code_hash) "
                "VALUES(?,?,?,?)",
                [(rid, user_id, salt, digest) for rid, salt, digest in stored],
            )
        return display

    def create_challenge(self, user_id: str, *, now: int | None = None) -> tuple[str, int]:
        current = int(time.time()) if now is None else int(now)
        token = new_secret()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE auth_mfa_challenges SET consumed_at=? "
                "WHERE user_id=? AND consumed_at IS NULL",
                (current, user_id),
            )
            db.execute(
                "INSERT INTO auth_mfa_challenges(challenge_id,user_id,token_hash,expires_at) "
                "VALUES(?,?,?,?)",
                (secrets.token_hex(16), user_id, token_digest(token), current + 300),
            )
        return token, current + 300

    def _challenge(self, db: sqlite3.Connection, token: str, now: int) -> sqlite3.Row | None:
        try:
            digest = token_digest(token)
        except (TypeError, ValueError):
            return None
        return db.execute(
            "SELECT * FROM auth_mfa_challenges WHERE token_hash=? "
            "AND consumed_at IS NULL AND expires_at>? AND attempts<5",
            (digest, now),
        ).fetchone()

    def _fail_challenge(self, token: str, now: int) -> None:
        try:
            digest = token_digest(token)
        except (TypeError, ValueError):
            return
        with self._connect() as db:
            db.execute(
                "UPDATE auth_mfa_challenges SET attempts=attempts+1, "
                "consumed_at=CASE WHEN attempts+1>=5 THEN ? ELSE consumed_at END "
                "WHERE token_hash=? AND consumed_at IS NULL AND expires_at>?",
                (now, digest, now),
            )

    def _consume_totp(self, user_id: str, secret: bytes, code: str, now: int) -> bool:
        matched = self._matching_step(secret, code, now)
        if matched is None:
            return False
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                "UPDATE auth_mfa_accounts SET last_totp_step=?, "
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                "WHERE user_id=? AND enabled=1 AND last_totp_step<?",
                (matched, user_id, matched),
            )
            return cur.rowcount == 1

    def verify_challenge(self, token: str, code: str, *, now: int | None = None) -> str | None:
        current = int(time.time()) if now is None else int(now)
        with self._connect() as db:
            challenge = self._challenge(db, token, current)
            if challenge is None:
                return None
            account = db.execute(
                "SELECT encrypted_secret FROM auth_mfa_accounts "
                "WHERE user_id=? AND enabled=1", (challenge["user_id"],)
            ).fetchone()
            recovery = db.execute(
                "SELECT recovery_id,salt,code_hash FROM auth_mfa_recovery_codes "
                "WHERE user_id=? AND consumed_at IS NULL", (challenge["user_id"],)
            ).fetchall()
        user_id = str(challenge["user_id"])
        valid_totp = False
        if account and account["encrypted_secret"]:
            secret = self._decrypt(bytes(account["encrypted_secret"]))
            valid_totp = self._consume_totp(user_id, secret, code, current)
        matched_recovery = None
        if not valid_totp and isinstance(code, str):
            normalized = code.strip().upper()
            for item in recovery:
                actual = hashlib.pbkdf2_hmac(
                    "sha256", normalized.encode(), bytes(item["salt"]), 200_000
                )
                if hmac.compare_digest(actual, bytes(item["code_hash"])):
                    matched_recovery = item["recovery_id"]
                    break
        if not valid_totp and matched_recovery is None:
            self._fail_challenge(token, current)
            return None
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            live = self._challenge(db, token, current)
            if live is None or live["user_id"] != user_id:
                return None
            if matched_recovery is not None:
                cur = db.execute(
                    "UPDATE auth_mfa_recovery_codes SET consumed_at=? "
                    "WHERE recovery_id=? AND consumed_at IS NULL",
                    (current, matched_recovery),
                )
                if cur.rowcount != 1:
                    return None
            cur = db.execute(
                "UPDATE auth_mfa_challenges SET consumed_at=? "
                "WHERE challenge_id=? AND consumed_at IS NULL",
                (current, live["challenge_id"]),
            )
            return user_id if cur.rowcount == 1 else None

    def verify_reauthentication(self, user_id: str, code: str, *, now: int | None = None) -> bool:
        current = int(time.time()) if now is None else int(now)
        with self._connect() as db:
            row = db.execute(
                "SELECT encrypted_secret FROM auth_mfa_accounts "
                "WHERE user_id=? AND enabled=1", (user_id,)
            ).fetchone()
        if row is None or not row["encrypted_secret"]:
            return False
        return self._consume_totp(
            user_id, self._decrypt(bytes(row["encrypted_secret"])), code, current
        )

    def rotate_recovery_codes(self, user_id: str) -> list[str]:
        display, stored = self._new_recovery_codes()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not self.is_enabled(user_id):
                raise ValueError("MFA is not enabled")
            db.execute("DELETE FROM auth_mfa_recovery_codes WHERE user_id=?", (user_id,))
            db.executemany(
                "INSERT INTO auth_mfa_recovery_codes(recovery_id,user_id,salt,code_hash) "
                "VALUES(?,?,?,?)",
                [(rid, user_id, salt, digest) for rid, salt, digest in stored],
            )
        return display

    def disable(self, user_id: str) -> bool:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cur = db.execute(
                "UPDATE auth_mfa_accounts SET encrypted_secret=NULL,pending_secret=NULL,"
                "pending_expires_at=NULL,enabled=0,last_totp_step=-1,"
                "updated_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                "WHERE user_id=? AND enabled=1", (user_id,)
            )
            if cur.rowcount:
                db.execute("DELETE FROM auth_mfa_recovery_codes WHERE user_id=?", (user_id,))
                db.execute(
                    "UPDATE auth_sessions SET revoked_at=strftime('%Y-%m-%dT%H:%M:%fZ','now') "
                    "WHERE user_id=? AND revoked_at IS NULL", (user_id,)
                )
            return cur.rowcount == 1
