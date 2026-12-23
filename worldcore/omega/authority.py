"""Cryptographically verifiable multi-domain approval for critical changes."""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Iterable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


class ApprovalDecision(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PENDING = "PENDING"


@dataclass(frozen=True, slots=True)
class ApprovalAuthority:
    authority_id: str
    domain: str
    public_key: bytes

    def __post_init__(self) -> None:
        if (
            not self.authority_id.strip()
            or not self.domain.strip()
            or len(self.public_key) != 32
        ):
            raise ValueError(
                "authority id, trust domain and 32-byte Ed25519 public key are required"
            )


@dataclass(frozen=True, slots=True)
class ApprovalVote:
    authority_id: str
    change_digest: str
    approve: bool
    issued_at: datetime
    expires_at: datetime
    nonce: str
    signature: bytes

    def __post_init__(self) -> None:
        if self.issued_at.tzinfo is None or self.expires_at.tzinfo is None:
            raise ValueError("approval timestamps must be timezone-aware")
        if self.expires_at <= self.issued_at or not self.nonce or not self.change_digest:
            raise ValueError("approval expiry, nonce and change digest are invalid")


class ApprovalNonceStore:
    """Persistent, atomic one-time-use registry for signed approval vote nonces."""

    def __init__(self, database: str | Path) -> None:
        self.database = str(database)
        self._lock = threading.RLock()
        with closing(self._connect()) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS consumed_approval_nonces (
                    authority_id TEXT NOT NULL,
                    nonce TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    consumed_at TEXT NOT NULL,
                    PRIMARY KEY (authority_id, nonce)
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_approval_nonce_expiry "
                "ON consumed_approval_nonces(expires_at)"
            )
            integrity = connection.execute("PRAGMA quick_check").fetchall()
            if integrity != [("ok",)]:
                raise sqlite3.DatabaseError(
                    "approval nonce database integrity check failed"
                )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        connection.execute("PRAGMA busy_timeout=10000")
        connection.execute("PRAGMA synchronous=FULL")
        return connection

    def consume(
        self,
        authority_id: str,
        nonce: str,
        expires_at: datetime,
        now: datetime,
    ) -> bool:
        """Atomically consume a nonce; False means it has already been used."""
        if not authority_id.strip() or not nonce.strip():
            return False
        if expires_at.tzinfo is None or now.tzinfo is None:
            return False
        if expires_at <= now:
            return False
        expiry = expires_at.astimezone(timezone.utc).isoformat()
        instant = now.astimezone(timezone.utc).isoformat()
        with self._lock, closing(self._connect()) as connection:
            transaction_started = False
            try:
                connection.execute("BEGIN IMMEDIATE")
                transaction_started = True
                connection.execute(
                    "DELETE FROM consumed_approval_nonces WHERE expires_at <= ?",
                    (instant,),
                )
                connection.execute(
                    """
                    INSERT INTO consumed_approval_nonces
                        (authority_id, nonce, expires_at, consumed_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (authority_id, nonce, expiry, instant),
                )
                connection.execute("COMMIT")
                transaction_started = False
                return True
            except sqlite3.IntegrityError:
                if transaction_started:
                    connection.execute("ROLLBACK")
                return False
            except Exception:
                if transaction_started:
                    connection.execute("ROLLBACK")
                raise


def _vote_payload(
    authority_id: str,
    change_digest: str,
    approve: bool,
    issued_at: datetime,
    expires_at: datetime,
    nonce: str,
) -> bytes:
    payload = {
        "authority_id": authority_id,
        "change_digest": change_digest,
        "approve": approve,
        "issued_at": issued_at.astimezone(timezone.utc).isoformat(),
        "expires_at": expires_at.astimezone(timezone.utc).isoformat(),
        "nonce": nonce,
        "schema": "omega-approval-v1",
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def create_vote(
    private_key: Ed25519PrivateKey,
    authority_id: str,
    change_digest: str,
    approve: bool,
    issued_at: datetime,
    expires_at: datetime,
    nonce: str,
) -> ApprovalVote:
    payload = _vote_payload(
        authority_id, change_digest, approve, issued_at, expires_at, nonce
    )
    return ApprovalVote(
        authority_id, change_digest, approve, issued_at, expires_at, nonce,
        private_key.sign(payload),
    )


class ApprovalQuorum:
    """2-of-N distinct trust domains; invalid, stale or replayed votes never allow."""

    def __init__(
        self,
        authorities: Iterable[ApprovalAuthority],
        required_domains: int = 2,
        nonce_store: ApprovalNonceStore | None = None,
        *,
        allow_ephemeral_nonce_store: bool = False,
    ) -> None:
        items = tuple(authorities)
        self._authorities = {item.authority_id: item for item in items}
        if len(self._authorities) != len(items):
            raise ValueError("authority ids must be unique")
        if required_domains < 1 or required_domains > len({a.domain for a in items}):
            raise ValueError("required quorum exceeds available independent trust domains")
        self.required_domains = required_domains
        if nonce_store is None and not allow_ephemeral_nonce_store:
            raise ValueError(
                "a persistent ApprovalNonceStore is required; "
                "ephemeral storage must be explicitly enabled for tests/development"
            )
        self._nonce_store = nonce_store or _MemoryApprovalNonceStore()

    def evaluate(
        self,
        change_digest: str,
        votes: Iterable[ApprovalVote],
        now: datetime | None = None,
    ) -> ApprovalDecision:
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise ValueError("evaluation time must be timezone-aware")
        positive: set[str] = set()
        negative: set[str] = set()
        seen_authorities: set[str] = set()
        for vote in votes:
            if vote.authority_id in seen_authorities:
                continue
            authority = self._authorities.get(vote.authority_id)
            if (
                authority is None
                or vote.change_digest != change_digest
                or not (vote.issued_at <= instant < vote.expires_at)
            ):
                continue
            try:
                Ed25519PublicKey.from_public_bytes(authority.public_key).verify(
                    vote.signature,
                    _vote_payload(
                        vote.authority_id, vote.change_digest, vote.approve,
                        vote.issued_at, vote.expires_at, vote.nonce,
                    ),
                )
            except (InvalidSignature, ValueError):
                continue
            # Consume only after all cryptographic and request checks succeed.
            if not self._nonce_store.consume(
                vote.authority_id, vote.nonce, vote.expires_at, instant
            ):
                continue
            seen_authorities.add(vote.authority_id)
            (positive if vote.approve else negative).add(authority.domain)
        if negative:
            return ApprovalDecision.REJECTED
        if len(positive) >= self.required_domains:
            return ApprovalDecision.APPROVED
        return ApprovalDecision.PENDING


class _MemoryApprovalNonceStore:
    """Process-local fallback for tests/development; not restart or multi-process safe."""

    def __init__(self) -> None:
        self._used: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    def consume(
        self, authority_id: str, nonce: str, expires_at: datetime, now: datetime
    ) -> bool:
        if expires_at.tzinfo is None or now.tzinfo is None or expires_at <= now:
            return False
        key = (authority_id, nonce)
        with self._lock:
            if key in self._used:
                return False
            self._used.add(key)
            return True


def public_key_bytes(private_key: Ed25519PrivateKey) -> bytes:
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
