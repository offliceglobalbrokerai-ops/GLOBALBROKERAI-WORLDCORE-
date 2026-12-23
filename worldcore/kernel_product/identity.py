"""Local account, session, recovery, MFA, and append-only audit services."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from cryptography.fernet import Fernet, InvalidToken

from worldcore.kernel_product.credentials import (
    generate_api_token, hash_api_token, hash_password, verify_api_token, verify_password,
)

_SESSION_TTL = 60 * 60 * 12
_RECOVERY_BYTES = 16
_TOTP_STEP = 30
_TOTP_DIGITS = 6


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_email(email: str) -> str:
    if not isinstance(email, str):
        raise ValueError("email must be a string")
    value = email.strip().casefold()
    if len(value) > 254 or value.count("@") != 1:
        raise ValueError("valid email address required")
    local, domain = value.split("@")
    if not local or not domain or "." not in domain or any(c.isspace() for c in value):
        raise ValueError("valid email address required")
    return value


def _totp(secret: bytes, counter: int) -> str:
    digest = hmac.new(secret, counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF) % 10**_TOTP_DIGITS
    return str(number).zfill(_TOTP_DIGITS)


def _verify_totp(secret: bytes, code: str, now: float | None = None) -> int | None:
    if not isinstance(code, str) or not code.isdigit() or len(code) != _TOTP_DIGITS:
        return None
    counter = int((time.time() if now is None else now) // _TOTP_STEP)
    for candidate in (counter - 1, counter, counter + 1):
        if candidate >= 0 and hmac.compare_digest(_totp(secret, candidate), code):
            return candidate
    return None


class IdentityError(Exception):
    """Expected identity workflow failure safe to expose as a generic API response."""


class IdentityStore:
    """SQLite identity store, separate from the kernel runtime database."""

    def __init__(self, database_path: str | Path | None = None, *, encryption_key: str | None = None):
        configured = database_path or os.environ.get(
            "WORLDCORE_IDENTITY_DB", "data/kernel_identity.sqlite3"
        )
        self.database_path = Path(configured).expanduser()
        self._encryption_key = encryption_key or os.environ.get(
            "WORLDCORE_IDENTITY_ENCRYPTION_KEY", ""
        )

    def _fernet(self) -> Fernet:
        try:
            return Fernet(self._encryption_key.encode("ascii"))
        except (ValueError, UnicodeError) as exc:
            raise IdentityError("MFA encryption key is not configured correctly") from exc

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        try:
            yield connection
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS identity_tenants (
                    tenant_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS identity_users (
                    user_id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'viewer',
                    tenant_id TEXT,
                    mfa_secret BLOB,
                    mfa_enabled INTEGER NOT NULL DEFAULT 0,
                    last_totp_counter INTEGER,
                    failed_logins INTEGER NOT NULL DEFAULT 0,
                    locked_until REAL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS identity_module_grants (
                    user_id TEXT NOT NULL REFERENCES identity_users(user_id) ON DELETE CASCADE,
                    module_id TEXT NOT NULL,
                    tenant_id TEXT,
                    permission TEXT NOT NULL CHECK(permission IN ('read','operate','admin')),
                    granted_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(user_id,module_id)
                );
                CREATE TABLE IF NOT EXISTS identity_sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES identity_users(user_id) ON DELETE CASCADE,
                    token_digest TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at REAL NOT NULL,
                    revoked_at TEXT,
                    last_seen_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS identity_sessions_user_idx
                    ON identity_sessions(user_id, expires_at);
                CREATE TABLE IF NOT EXISTS identity_recovery_codes (
                    code_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL REFERENCES identity_users(user_id) ON DELETE CASCADE,
                    code_digest TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    used_at TEXT
                );
                CREATE TABLE IF NOT EXISTS identity_settings (
                    setting_key TEXT PRIMARY KEY,
                    setting_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS identity_audit (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    occurred_at TEXT NOT NULL,
                    actor_id TEXT,
                    action TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    entry_hash TEXT NOT NULL UNIQUE
                );
                CREATE TRIGGER IF NOT EXISTS identity_audit_no_update
                    BEFORE UPDATE ON identity_audit
                    BEGIN SELECT RAISE(ABORT, 'identity audit is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS identity_audit_no_delete
                    BEFORE DELETE ON identity_audit
                    BEGIN SELECT RAISE(ABORT, 'identity audit is append-only'); END;
            """)
            module_columns = {
                row["name"] for row in db.execute(
                    "PRAGMA table_info(identity_module_grants)"
                ).fetchall()
            }
            if "tenant_id" not in module_columns:
                db.execute("ALTER TABLE identity_module_grants ADD COLUMN tenant_id TEXT")
            # Preserve the one-time bootstrap boundary across later owner role changes.
            if db.execute("SELECT 1 FROM identity_users WHERE role='owner' LIMIT 1").fetchone():
                db.execute(
                    "INSERT OR IGNORE INTO identity_settings(setting_key,setting_value,updated_at) "
                    "VALUES('owner_bootstrap_consumed','1',?)",
                    (_utc_now(),),
                )
        try:
            os.chmod(self.database_path, 0o600)
        except OSError:
            pass

    def _audit(self, db: sqlite3.Connection, actor_id: str | None, action: str, detail: dict) -> None:
        previous = db.execute(
            "SELECT entry_hash FROM identity_audit ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["entry_hash"] if previous else "0" * 64
        occurred = _utc_now()
        detail_json = json.dumps(detail, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        material = json.dumps(
            [occurred, actor_id, action, detail_json, previous_hash],
            separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")
        entry_hash = hashlib.sha256(material).hexdigest()
        db.execute(
            "INSERT INTO identity_audit(occurred_at,actor_id,action,detail_json,previous_hash,entry_hash) "
            "VALUES(?,?,?,?,?,?)",
            (occurred, actor_id, action, detail_json, previous_hash, entry_hash),
        )

    def register(self, email: str, password: str, *, tenant_id: str | None = None) -> dict:
        normalized = _normalize_email(email)
        password_hash = hash_password(password)
        user_id = "usr_" + secrets.token_urlsafe(18)
        now = _utc_now()
        self.initialize()
        try:
            with self._connect() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    "INSERT INTO identity_users(user_id,email,password_hash,tenant_id,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (user_id, normalized, password_hash, tenant_id, now, now),
                )
                self._audit(db, user_id, "account.created", {"email": normalized})
                db.commit()
        except sqlite3.IntegrityError as exc:
            raise IdentityError("account could not be created") from exc
        return {"user_id": user_id, "email": normalized, "role": "viewer", "tenant_id": tenant_id}

    def _issue_session(self, db: sqlite3.Connection, user: sqlite3.Row) -> dict:
        token = generate_api_token()
        now = time.time()
        session_id = "ses_" + secrets.token_urlsafe(16)
        expires = now + _SESSION_TTL
        db.execute(
            "INSERT INTO identity_sessions(session_id,user_id,token_digest,created_at,expires_at,last_seen_at) "
            "VALUES(?,?,?,?,?,?)",
            (session_id, user["user_id"], hash_api_token(token), _utc_now(), expires, _utc_now()),
        )
        self._audit(db, user["user_id"], "session.created", {"session_id": session_id})
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": datetime.fromtimestamp(expires, timezone.utc).isoformat(),
            "user": self._public_user(user),
        }

    @staticmethod
    def _public_user(user: sqlite3.Row) -> dict:
        return {
            "user_id": user["user_id"], "email": user["email"],
            "role": user["role"], "tenant_id": user["tenant_id"],
            "mfa_enabled": bool(user["mfa_enabled"]),
        }

    def login(self, email: str, password: str, *, mfa_code: str | None = None) -> dict:
        normalized = _normalize_email(email)
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT * FROM identity_users WHERE email=?", (normalized,)).fetchone()
            now = time.time()
            if user is None:
                self._audit(db, None, "login.denied", {"reason": "invalid_credentials"})
                db.commit()
                raise IdentityError("invalid credentials")
            if user["locked_until"] and user["locked_until"] > now:
                self._audit(db, user["user_id"], "login.denied", {"reason": "temporarily_locked"})
                db.commit()
                raise IdentityError("account temporarily locked")
            if not verify_password(password, user["password_hash"]):
                failures = user["failed_logins"] + 1
                locked_until = now + 900 if failures >= 5 else None
                db.execute(
                    "UPDATE identity_users SET failed_logins=?,locked_until=?,updated_at=? WHERE user_id=?",
                    (0 if locked_until else failures, locked_until, _utc_now(), user["user_id"]),
                )
                self._audit(db, user["user_id"], "login.denied", {"reason": "invalid_credentials"})
                db.commit()
                raise IdentityError("invalid credentials")
            if user["mfa_enabled"]:
                if not mfa_code or not user["mfa_secret"]:
                    failures = user["failed_logins"] + 1
                    locked_until = now + 900 if failures >= 5 else None
                    db.execute(
                        "UPDATE identity_users SET failed_logins=?,locked_until=?,updated_at=? WHERE user_id=?",
                        (0 if locked_until else failures, locked_until, _utc_now(), user["user_id"]),
                    )
                    self._audit(db, user["user_id"], "login.denied", {"reason": "mfa_required"})
                    db.commit()
                    raise IdentityError("MFA code required")
                try:
                    secret = self._fernet().decrypt(user["mfa_secret"])
                except (InvalidToken, IdentityError):
                    db.commit()
                    raise IdentityError("MFA configuration unavailable")
                counter = _verify_totp(secret, mfa_code)
                if counter is None or (
                    user["last_totp_counter"] is not None
                    and counter <= user["last_totp_counter"]
                ):
                    failures = user["failed_logins"] + 1
                    locked_until = now + 900 if failures >= 5 else None
                    db.execute(
                        "UPDATE identity_users SET failed_logins=?,locked_until=?,updated_at=? WHERE user_id=?",
                        (0 if locked_until else failures, locked_until, _utc_now(), user["user_id"]),
                    )
                    self._audit(db, user["user_id"], "login.denied", {"reason": "invalid_mfa"})
                    db.commit()
                    raise IdentityError("invalid MFA code")
                db.execute(
                    "UPDATE identity_users SET last_totp_counter=?,failed_logins=0,locked_until=NULL "
                    "WHERE user_id=?", (counter, user["user_id"]),
                )
            else:
                db.execute(
                    "UPDATE identity_users SET failed_logins=0,locked_until=NULL WHERE user_id=?",
                    (user["user_id"],),
                )
            user = db.execute("SELECT * FROM identity_users WHERE user_id=?", (user["user_id"],)).fetchone()
            result = self._issue_session(db, user)
            db.commit()
            return result

    def authenticate(self, token: str) -> dict:
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT s.session_id,s.expires_at,s.revoked_at,u.* FROM identity_sessions s "
                "JOIN identity_users u ON u.user_id=s.user_id WHERE s.token_digest=?",
                (hash_api_token(token),),
            ).fetchone()
            now = time.time()
            if row is None or row["revoked_at"] is not None or row["expires_at"] <= now:
                db.commit()
                raise IdentityError("invalid or expired session")
            db.execute(
                "UPDATE identity_sessions SET last_seen_at=? WHERE session_id=?",
                (_utc_now(), row["session_id"]),
            )
            db.commit()
            return self._public_user(row)

    def logout(self, token: str) -> None:
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT session_id,user_id FROM identity_sessions WHERE token_digest=?",
                (hash_api_token(token),),
            ).fetchone()
            if row:
                db.execute(
                    "UPDATE identity_sessions SET revoked_at=? WHERE session_id=? AND revoked_at IS NULL",
                    (_utc_now(), row["session_id"]),
                )
                self._audit(db, row["user_id"], "session.revoked", {"session_id": row["session_id"]})
            db.commit()

    def revoke_all_sessions(self, user_id: str) -> int:
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute(
                "UPDATE identity_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
                (_utc_now(), user_id),
            )
            count = result.rowcount
            self._audit(db, user_id, "sessions.revoked_all", {"count": count})
            db.commit()
            return count

    def list_sessions(self, user_id: str) -> list[dict]:
        """List session metadata for one account without exposing bearer credentials."""
        self.initialize()
        with self._connect() as db:
            rows = db.execute(
                "SELECT session_id,created_at,expires_at,revoked_at,last_seen_at "
                "FROM identity_sessions WHERE user_id=? ORDER BY created_at DESC",
                (user_id,),
            ).fetchall()
            return [
                {
                    "session_id": row["session_id"],
                    "created_at": row["created_at"],
                    "expires_at": datetime.fromtimestamp(row["expires_at"], timezone.utc).isoformat(),
                    "last_seen_at": row["last_seen_at"],
                    "revoked_at": row["revoked_at"],
                    "active": row["revoked_at"] is None and row["expires_at"] > time.time(),
                }
                for row in rows
            ]

    def revoke_other_sessions(self, user_id: str, current_token: str) -> int:
        """Revoke every active session except the authenticated current session."""
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute(
                "SELECT session_id FROM identity_sessions "
                "WHERE user_id=? AND token_digest=? AND revoked_at IS NULL AND expires_at>?",
                (user_id, hash_api_token(current_token), time.time()),
            ).fetchone()
            if current is None:
                db.rollback()
                raise IdentityError("current session is invalid")
            result = db.execute(
                "UPDATE identity_sessions SET revoked_at=? "
                "WHERE user_id=? AND revoked_at IS NULL AND session_id<>?",
                (_utc_now(), user_id, current["session_id"]),
            )
            count = result.rowcount
            self._audit(db, user_id, "sessions.other_sessions_revoked", {"count": count})
            db.commit()
            return count

    def create_recovery_codes(self, user_id: str, *, count: int = 8) -> list[str]:
        if not 1 <= count <= 12:
            raise ValueError("recovery code count must be between 1 and 12")
        self.initialize()
        codes = [secrets.token_urlsafe(_RECOVERY_BYTES) for _ in range(count)]
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT user_id FROM identity_users WHERE user_id=?", (user_id,)).fetchone()
            if not user:
                raise IdentityError("account not found")
            db.execute("DELETE FROM identity_recovery_codes WHERE user_id=?", (user_id,))
            for code in codes:
                db.execute(
                    "INSERT INTO identity_recovery_codes(code_id,user_id,code_digest,created_at) VALUES(?,?,?,?)",
                    ("rc_" + secrets.token_urlsafe(10), user_id, hash_api_token(code), _utc_now()),
                )
            self._audit(db, user_id, "recovery_codes.created", {"count": count})
            db.commit()
        return codes

    def recover_password(self, email: str, recovery_code: str, new_password: str) -> None:
        normalized = _normalize_email(email)
        new_hash = hash_password(new_password)
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT user_id FROM identity_users WHERE email=?", (normalized,)).fetchone()
            if not user:
                db.commit()
                raise IdentityError("recovery could not be completed")
            codes = db.execute(
                "SELECT code_id,code_digest FROM identity_recovery_codes "
                "WHERE user_id=? AND used_at IS NULL", (user["user_id"],),
            ).fetchall()
            match = next((item for item in codes if verify_api_token(recovery_code, item["code_digest"])), None)
            if match is None:
                self._audit(db, user["user_id"], "recovery.denied", {})
                db.commit()
                raise IdentityError("recovery could not be completed")
            db.execute(
                "UPDATE identity_recovery_codes SET used_at=? WHERE code_id=?",
                (_utc_now(), match["code_id"]),
            )
            db.execute(
                "UPDATE identity_users SET password_hash=?,failed_logins=0,locked_until=NULL,updated_at=? "
                "WHERE user_id=?", (new_hash, _utc_now(), user["user_id"]),
            )
            db.execute(
                "UPDATE identity_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
                (_utc_now(), user["user_id"]),
            )
            self._audit(db, user["user_id"], "password.recovered", {"sessions_revoked": True})
            db.commit()

    def begin_mfa_enrollment(self, user_id: str) -> dict:
        self.initialize()
        secret = secrets.token_bytes(20)
        encoded = base64.b32encode(secret).decode("ascii").rstrip("=")
        encrypted = self._fernet().encrypt(secret)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE identity_users SET mfa_secret=?,mfa_enabled=0,updated_at=? WHERE user_id=?",
                (encrypted, _utc_now(), user_id),
            )
            if db.total_changes == 0:
                raise IdentityError("account not found")
            self._audit(db, user_id, "mfa.enrollment_started", {})
            db.commit()
        return {"secret": encoded, "issuer": "GLOBALBROKERAI Kernel Core", "otpauth_uri": f"otpauth://totp/GLOBALBROKERAI%20Kernel%20Core:{user_id}?secret={encoded}&issuer=GLOBALBROKERAI%20Kernel%20Core&algorithm=SHA1&digits=6&period=30"}

    def confirm_mfa_enrollment(self, user_id: str, code: str) -> None:
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute(
                "SELECT mfa_secret FROM identity_users WHERE user_id=?", (user_id,)
            ).fetchone()
            if not user or not user["mfa_secret"]:
                db.commit()
                raise IdentityError("MFA enrollment not started")
            try:
                secret = self._fernet().decrypt(user["mfa_secret"])
            except (InvalidToken, IdentityError) as exc:
                db.commit()
                raise IdentityError("MFA configuration unavailable") from exc
            counter = _verify_totp(secret, code)
            if counter is None:
                db.commit()
                raise IdentityError("invalid MFA code")
            db.execute(
                "UPDATE identity_users SET mfa_enabled=1,last_totp_counter=?,updated_at=? WHERE user_id=?",
                (counter, _utc_now(), user_id),
            )
            self._audit(db, user_id, "mfa.enabled", {})
            db.commit()

    def bootstrap_owner(self, email: str, password: str, bootstrap_token: str) -> dict:
        """Create the first owner only when a strong one-time local bootstrap secret is configured."""
        configured = os.environ.get("WORLDCORE_IDENTITY_BOOTSTRAP_TOKEN", "")
        if len(configured.encode("utf-8")) < 32 or not isinstance(bootstrap_token, str):
            raise IdentityError("owner bootstrap is not configured")
        if not hmac.compare_digest(configured.encode("utf-8"), bootstrap_token.encode("utf-8")):
            raise IdentityError("owner bootstrap denied")
        normalized = _normalize_email(email)
        password_hash = hash_password(password)
        user_id = "usr_" + secrets.token_urlsafe(18)
        now = _utc_now()
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            consumed = db.execute(
                "SELECT setting_value FROM identity_settings WHERE setting_key='owner_bootstrap_consumed'"
            ).fetchone()
            if consumed is not None or db.execute(
                "SELECT 1 FROM identity_users WHERE role='owner' LIMIT 1"
            ).fetchone():
                db.rollback()
                raise IdentityError("owner bootstrap is already closed")
            db.execute(
                "INSERT INTO identity_users(user_id,email,password_hash,role,created_at,updated_at) "
                "VALUES(?,?,?,'owner',?,?)",
                (user_id, normalized, password_hash, now, now),
            )
            db.execute(
                "INSERT INTO identity_settings(setting_key,setting_value,updated_at) VALUES(?,?,?)",
                ("owner_bootstrap_consumed", "1", now),
            )
            self._audit(db, user_id, "account.owner_bootstrapped", {"email": normalized})
            db.commit()
        return {"user_id": user_id, "email": normalized, "role": "owner"}

    def grant_module_access(
        self, actor_session_token: str, target_user_id: str, module_id: str, permission: str
    ) -> None:
        """Grant one explicit module capability to a user from a live owner session."""
        if (
            not isinstance(module_id, str) or not module_id.strip()
            or len(module_id) > 128 or any(char.isspace() for char in module_id)
        ):
            raise IdentityError("invalid module identifier")
        if not isinstance(permission, str) or permission not in {"read", "operate", "admin"}:
            raise IdentityError("invalid module permission")
        if (
            not isinstance(target_user_id, str) or not target_user_id.strip()
            or len(target_user_id) > 128
        ):
            raise IdentityError("invalid target user identifier")
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            actor = db.execute(
                "SELECT u.user_id,u.role FROM identity_sessions s "
                "JOIN identity_users u ON u.user_id=s.user_id "
                "WHERE s.token_digest=? AND s.revoked_at IS NULL AND s.expires_at>?",
                (hash_api_token(actor_session_token), time.time()),
            ).fetchone()
            if actor is None or actor["role"] != "owner":
                db.rollback()
                raise IdentityError("module access change is not authorized")
            target = db.execute(
                "SELECT user_id,tenant_id FROM identity_users WHERE user_id=?", (target_user_id,)
            ).fetchone()
            if target is None:
                db.rollback()
                raise IdentityError("account not found")
            if not target["tenant_id"]:
                db.rollback()
                raise IdentityError("module access requires an assigned workspace")
            db.execute(
                "INSERT INTO identity_module_grants(user_id,module_id,tenant_id,permission,granted_by,created_at) "
                "VALUES(?,?,?,?,?,?) ON CONFLICT(user_id,module_id) DO UPDATE SET "
                "tenant_id=excluded.tenant_id,permission=excluded.permission,"
                "granted_by=excluded.granted_by,created_at=excluded.created_at",
                (target_user_id, module_id, target["tenant_id"], permission, actor["user_id"], _utc_now()),
            )
            self._audit(
                db, actor["user_id"], "authorization.module_access_granted",
                {"target_user_id": target_user_id, "module_id": module_id, "permission": permission},
            )
            db.commit()

    def list_module_access(self, user_id: str) -> list[dict]:
        self.initialize()
        with self._connect() as db:
            rows = db.execute(
                "SELECT module_id,permission,granted_by,created_at "
                "FROM identity_module_grants WHERE user_id=? AND tenant_id=("
                "SELECT tenant_id FROM identity_users WHERE user_id=?) ORDER BY module_id",
                (user_id, user_id),
            ).fetchall()
            return [dict(row) for row in rows]

    def require_tenant_membership(
        self, tenant_id: str, user_id: str, minimum_role: str = "member"
    ) -> dict:
        """Resolve current workspace membership for the durable execution supervisor."""
        if (
            not isinstance(tenant_id, str) or not tenant_id.strip()
            or tenant_id != tenant_id.strip() or len(tenant_id) > 128
            or not isinstance(user_id, str) or not user_id.strip()
            or user_id != user_id.strip() or len(user_id) > 128
            or minimum_role not in {"member", "viewer"}
        ):
            raise PermissionError("valid tenant membership context is required")
        self.initialize()
        with self._connect() as db:
            row = db.execute(
                "SELECT user_id,role,tenant_id FROM identity_users WHERE user_id=?",
                (user_id,),
            ).fetchone()
        if (
            row is None or row["tenant_id"] != tenant_id
            or row["role"] not in {"viewer", "operator", "security_admin", "owner"}
        ):
            raise PermissionError("user is not a member of the requested workspace")
        return {
            "user_id": row["user_id"],
            "tenant_id": row["tenant_id"],
            "role": row["role"],
        }

    def can_access_module(self, user_id: str, module_id: str, permission: str = "read") -> bool:
        if (
            not isinstance(permission, str) or permission not in {"read", "operate", "admin"}
            or not isinstance(module_id, str) or not module_id.strip()
        ):
            return False
        self.initialize()
        with self._connect() as db:
            user = db.execute(
                "SELECT role,tenant_id FROM identity_users WHERE user_id=?", (user_id,)
            ).fetchone()
            if user is None:
                return False
            if user["role"] == "owner":
                return True
            if not user["tenant_id"]:
                return False
            grant = db.execute(
                "SELECT permission FROM identity_module_grants "
                "WHERE user_id=? AND module_id=? AND tenant_id=?",
                (user_id, module_id, user["tenant_id"]),
            ).fetchone()
        if grant is None:
            return False
        levels = {"read": 1, "operate": 2, "admin": 3}
        return levels[grant["permission"]] >= levels[permission]

    def create_tenant(self, actor_session_token: str, name: str) -> dict:
        """Create a workspace only from a live owner session."""
        normalized = name.strip() if isinstance(name, str) else ""
        if not normalized or len(normalized) > 120:
            raise IdentityError("tenant name must contain 1 to 120 characters")
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            actor = db.execute(
                "SELECT u.user_id,u.role FROM identity_sessions s "
                "JOIN identity_users u ON u.user_id=s.user_id "
                "WHERE s.token_digest=? AND s.revoked_at IS NULL AND s.expires_at>?",
                (hash_api_token(actor_session_token), time.time()),
            ).fetchone()
            if actor is None or actor["role"] != "owner":
                db.rollback()
                raise IdentityError("tenant creation is not authorized")
            tenant_id = "ten_" + secrets.token_urlsafe(16)
            created_at = _utc_now()
            db.execute(
                "INSERT INTO identity_tenants(tenant_id,name,created_by,created_at) VALUES(?,?,?,?)",
                (tenant_id, normalized, actor["user_id"], created_at),
            )
            self._audit(db, actor["user_id"], "tenant.created", {"tenant_id": tenant_id, "name": normalized})
            db.commit()
            return {"tenant_id": tenant_id, "name": normalized, "created_by": actor["user_id"], "created_at": created_at}

    def list_tenants(self, user_id: str, *, is_owner: bool = False) -> list[dict]:
        """Owners see all workspaces; other users see only their assigned workspace."""
        self.initialize()
        with self._connect() as db:
            if is_owner:
                rows = db.execute(
                    "SELECT tenant_id,name,created_by,created_at FROM identity_tenants ORDER BY name"
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT t.tenant_id,t.name,t.created_by,t.created_at "
                    "FROM identity_tenants t JOIN identity_users u ON u.tenant_id=t.tenant_id "
                    "WHERE u.user_id=? ORDER BY t.name",
                    (user_id,),
                ).fetchall()
            return [dict(row) for row in rows]

    def assign_user_tenant(
        self, actor_session_token: str, target_user_id: str, tenant_id: str | None
    ) -> None:
        """Assign or remove a user's single workspace membership with owner authorization."""
        if tenant_id is not None and (
            not isinstance(tenant_id, str) or not tenant_id.strip() or len(tenant_id) > 128
        ):
            raise IdentityError("invalid workspace identifier")
        if (
            not isinstance(target_user_id, str) or not target_user_id.strip()
            or len(target_user_id) > 128
        ):
            raise IdentityError("invalid target user identifier")
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            actor = db.execute(
                "SELECT u.user_id,u.role FROM identity_sessions s "
                "JOIN identity_users u ON u.user_id=s.user_id "
                "WHERE s.token_digest=? AND s.revoked_at IS NULL AND s.expires_at>?",
                (hash_api_token(actor_session_token), time.time()),
            ).fetchone()
            if actor is None or actor["role"] != "owner":
                db.rollback()
                raise IdentityError("tenant membership change is not authorized")
            if tenant_id is not None and not db.execute(
                "SELECT 1 FROM identity_tenants WHERE tenant_id=?", (tenant_id,)
            ).fetchone():
                db.rollback()
                raise IdentityError("workspace not found")
            target = db.execute(
                "SELECT user_id,tenant_id FROM identity_users WHERE user_id=?", (target_user_id,)
            ).fetchone()
            if target is None:
                db.rollback()
                raise IdentityError("account not found")
            previous = target["tenant_id"]
            db.execute(
                "UPDATE identity_users SET tenant_id=?,updated_at=? WHERE user_id=?",
                (tenant_id, _utc_now(), target_user_id),
            )
            revoked_grants = 0
            if previous != tenant_id:
                revoked_grants = db.execute(
                    "DELETE FROM identity_module_grants WHERE user_id=?", (target_user_id,)
                ).rowcount
            self._audit(
                db, actor["user_id"], "tenant.membership_changed",
                {
                    "target_user_id": target_user_id, "previous_tenant_id": previous,
                    "tenant_id": tenant_id, "module_grants_revoked": revoked_grants,
                },
            )
            db.commit()

    def set_role(self, actor_session_token: str, target_user_id: str, new_role: str) -> None:
        """Change a role only when the supplied live session belongs to an owner."""
        from worldcore.kernel_product.authorization import AuthorizationPolicy, Principal, ROLE_PERMISSIONS

        if not isinstance(new_role, str) or new_role not in ROLE_PERMISSIONS:
            raise IdentityError("unknown role")
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            actor = db.execute(
                "SELECT u.user_id,u.role,u.tenant_id,s.session_id "
                "FROM identity_sessions s JOIN identity_users u ON u.user_id=s.user_id "
                "WHERE s.token_digest=? AND s.revoked_at IS NULL AND s.expires_at>?",
                (hash_api_token(actor_session_token), time.time()),
            ).fetchone()
            if actor is None:
                db.rollback()
                raise IdentityError("role change is not authorized")
            try:
                AuthorizationPolicy().require(
                    Principal(actor_id=actor["user_id"], role=actor["role"], tenant_id=actor["tenant_id"]),
                    "kernel.roles.manage",
                )
            except (ValueError, PermissionError) as exc:
                db.rollback()
                raise IdentityError("role change is not authorized") from exc
            target = db.execute(
                "SELECT user_id,role FROM identity_users WHERE user_id=?", (target_user_id,)
            ).fetchone()
            if not target:
                db.rollback()
                raise IdentityError("account not found")
            previous_role = target["role"]
            db.execute(
                "UPDATE identity_users SET role=?,updated_at=? WHERE user_id=?",
                (new_role, _utc_now(), target_user_id),
            )
            self._audit(
                db, actor["user_id"], "authorization.role_changed",
                {"target_user_id": target_user_id, "previous_role": previous_role, "new_role": new_role},
            )
            db.commit()

    def record_security_event(
        self, actor_session_token: str, action: str, detail: dict
    ) -> None:
        """Append a security event only for a currently live authenticated session."""
        if (
            not isinstance(action, str)
            or not action.startswith("kernel.worker.")
            or len(action) > 128
            or not isinstance(detail, dict)
        ):
            raise IdentityError("invalid security event")
        try:
            encoded = json.dumps(
                detail, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise IdentityError("invalid security event detail") from exc
        if len(encoded.encode("utf-8")) > 8192:
            raise IdentityError("security event detail is too large")
        self.initialize()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            actor = db.execute(
                "SELECT u.user_id,u.role,u.tenant_id FROM identity_sessions s "
                "JOIN identity_users u ON u.user_id=s.user_id "
                "WHERE s.token_digest=? AND s.revoked_at IS NULL AND s.expires_at>?",
                (hash_api_token(actor_session_token), time.time()),
            ).fetchone()
            if actor is None:
                db.rollback()
                raise IdentityError("security event requires a live session")
            if action == "kernel.worker.admission_changed":
                tenant_id = detail.get("tenant_id")
                accepting = detail.get("accepting")
                if (
                    not isinstance(tenant_id, str) or not tenant_id.strip()
                    or not isinstance(accepting, bool)
                    or actor["tenant_id"] != tenant_id
                    or actor["role"] != "owner"
                ):
                    db.rollback()
                    raise IdentityError("worker admission changes require workspace owner")
            if action == "kernel.worker.cancel_requested":
                tenant_id = detail.get("tenant_id")
                module_id = detail.get("module_id")
                if (
                    not isinstance(tenant_id, str) or not tenant_id.strip()
                    or not isinstance(module_id, str) or not module_id.strip()
                    or actor["tenant_id"] != tenant_id
                    or actor["role"] not in {"operator", "owner"}
                ):
                    db.rollback()
                    raise IdentityError("worker cancellation authorization denied")
                if actor["role"] != "owner":
                    grant = db.execute(
                        "SELECT permission FROM identity_module_grants "
                        "WHERE user_id=? AND module_id=? AND tenant_id=?",
                        (actor["user_id"], module_id, tenant_id),
                    ).fetchone()
                    levels = {"read": 1, "operate": 2, "admin": 3}
                    if grant is None or levels.get(grant["permission"], 0) < levels["operate"]:
                        db.rollback()
                        raise IdentityError("worker cancellation requires module operate access")
            self._audit(db, actor["user_id"], action, detail)
            db.commit()

    def audit_events(self, *, limit: int = 100) -> dict:
        self.initialize()
        limit = max(1, min(int(limit), 500))
        with self._connect() as db:
            rows = db.execute(
                "SELECT sequence,occurred_at,actor_id,action,detail_json,previous_hash,entry_hash "
                "FROM identity_audit ORDER BY sequence DESC LIMIT ?", (limit,),
            ).fetchall()
            previous = "0" * 64
            all_rows = db.execute(
                "SELECT occurred_at,actor_id,action,detail_json,previous_hash,entry_hash "
                "FROM identity_audit ORDER BY sequence ASC"
            ).fetchall()
            valid = True
            for row in all_rows:
                material = json.dumps(
                    [row["occurred_at"],row["actor_id"],row["action"],row["detail_json"],previous],
                    separators=(",", ":"), ensure_ascii=False,
                ).encode("utf-8")
                calculated = hashlib.sha256(material).hexdigest()
                if row["previous_hash"] != previous or not hmac.compare_digest(calculated, row["entry_hash"]):
                    valid = False
                    break
                previous = row["entry_hash"]
            return {
                "integrity": "valid" if valid else "invalid",
                "entries": [
                    {
                        "sequence": row["sequence"], "occurred_at": row["occurred_at"],
                        "actor_id": row["actor_id"], "action": row["action"],
                        "detail": json.loads(row["detail_json"]),
                        "entry_hash": row["entry_hash"],
                    } for row in rows
                ],
            }
