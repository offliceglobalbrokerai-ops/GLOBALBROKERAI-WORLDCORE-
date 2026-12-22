"""Stable, provider-neutral contracts for the OMEGA control plane."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Mapping


class Decision(StrEnum):
    ALLOW = "ALLOW"
    DENY = "DENY"
    REQUIRE_APPROVAL = "REQUIRE_APPROVAL"


@dataclass(frozen=True, slots=True)
class Principal:
    principal_id: str
    kind: str
    roles: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not self.principal_id.strip() or not self.kind.strip():
            raise ValueError("principal identity and kind are required")


@dataclass(frozen=True, slots=True)
class Capability:
    capability_id: str
    subject_id: str
    actions: frozenset[str]
    resources: frozenset[str]
    expires_at: datetime
    issuer: str
    revoked: bool = False

    def __post_init__(self) -> None:
        if self.expires_at.tzinfo is None:
            raise ValueError("capability expiry must be timezone-aware")
        if not self.capability_id or not self.subject_id or not self.issuer:
            raise ValueError("capability identity, subject and issuer are required")

    def permits(self, subject_id: str, action: str, resource: str,
                now: datetime | None = None) -> bool:
        instant = now or datetime.now(timezone.utc)
        return (
            not self.revoked
            and self.subject_id == subject_id
            and action in self.actions
            and resource in self.resources
            and instant.tzinfo is not None
            and instant < self.expires_at
        )


@dataclass(frozen=True, slots=True)
class OperationRequest:
    request_id: str
    principal: Principal
    action: str
    resource: str
    risk: str = "normal"
    context: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not all((self.request_id, self.action, self.resource)):
            raise ValueError("request id, action and resource are required")


@dataclass(frozen=True, slots=True)
class PolicyResult:
    decision: Decision
    reason: str
    policy_version: str
    approval_required: bool = False
