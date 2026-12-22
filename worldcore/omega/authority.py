"""Cryptographically verifiable multi-domain approval for critical changes."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from typing import Iterable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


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
        if not self.authority_id.strip() or not self.domain.strip() or len(self.public_key) != 32:
            raise ValueError("authority id, trust domain and 32-byte Ed25519 public key are required")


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


def _vote_payload(authority_id: str, change_digest: str, approve: bool,
                  issued_at: datetime, expires_at: datetime, nonce: str) -> bytes:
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


def create_vote(private_key: Ed25519PrivateKey, authority_id: str, change_digest: str,
                approve: bool, issued_at: datetime, expires_at: datetime,
                nonce: str) -> ApprovalVote:
    payload = _vote_payload(authority_id, change_digest, approve, issued_at, expires_at, nonce)
    return ApprovalVote(authority_id, change_digest, approve, issued_at, expires_at,
                        nonce, private_key.sign(payload))


class ApprovalQuorum:
    """2-of-N distinct trust domains; invalid, stale or conflicting votes never allow."""
    def __init__(self, authorities: Iterable[ApprovalAuthority], required_domains: int = 2) -> None:
        items = tuple(authorities)
        self._authorities = {item.authority_id: item for item in items}
        if len(self._authorities) != len(items):
            raise ValueError("authority ids must be unique")
        if required_domains < 1 or required_domains > len({a.domain for a in items}):
            raise ValueError("required quorum exceeds available independent trust domains")
        self.required_domains = required_domains

    def evaluate(self, change_digest: str, votes: Iterable[ApprovalVote],
                 now: datetime | None = None) -> ApprovalDecision:
        instant = now or datetime.now(timezone.utc)
        if instant.tzinfo is None:
            raise ValueError("evaluation time must be timezone-aware")
        seen_authorities: set[str] = set()
        positive_domains: set[str] = set()
        negative_domains: set[str] = set()
        for vote in votes:
            if vote.authority_id in seen_authorities:
                continue
            seen_authorities.add(vote.authority_id)
            authority = self._authorities.get(vote.authority_id)
            if authority is None or vote.change_digest != change_digest:
                continue
            if not (vote.issued_at <= instant < vote.expires_at):
                continue
            try:
                Ed25519PublicKey.from_public_bytes(authority.public_key).verify(
                    vote.signature,
                    _vote_payload(vote.authority_id, vote.change_digest, vote.approve,
                                  vote.issued_at, vote.expires_at, vote.nonce),
                )
            except (InvalidSignature, ValueError):
                continue
            (positive_domains if vote.approve else negative_domains).add(authority.domain)
        if positive_domains & negative_domains or negative_domains:
            return ApprovalDecision.REJECTED
        if len(positive_domains) >= self.required_domains:
            return ApprovalDecision.APPROVED
        return ApprovalDecision.PENDING


def public_key_bytes(private_key: Ed25519PrivateKey) -> bytes:
    return private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
