"""OMEGA-controlled agent directory and bounded task delegation."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock

from .audit import AuditLog
from .contracts import Capability
from .revocation import RevocationRegistry

OMEGA_ID = "OMEGA-OMNISHIELD-GENESIS"


@dataclass(frozen=True, slots=True)
class AgentProfile:
    agent_id: str
    role: str
    allowed_actions: frozenset[str]
    enabled: bool = True


@dataclass(frozen=True, slots=True)
class AgentDelegation:
    task_id: str
    agent_id: str
    purpose: str
    capability: Capability
    state: str = "ACTIVE"


class DelegationError(ValueError):
    pass


class OmegaOrchestrator:
    """OMEGA assigns least-privilege, expiring capabilities; agents cannot self-expand them."""

    def __init__(
        self,
        revocations: RevocationRegistry,
        audit: AuditLog | None = None,
        max_task_lifetime: timedelta = timedelta(hours=24),
    ) -> None:
        if max_task_lifetime <= timedelta(0) or max_task_lifetime > timedelta(hours=24):
            raise ValueError("task lifetime must be positive and no longer than 24 hours")
        self.revocations = revocations
        self.audit = audit
        self.max_task_lifetime = max_task_lifetime
        self._agents: dict[str, AgentProfile] = {}
        self._tasks: dict[str, AgentDelegation] = {}
        self._lock = RLock()

    def register_agent(self, profile: AgentProfile) -> None:
        if (
            not profile.agent_id.strip()
            or profile.agent_id.strip().casefold() in {"omega", OMEGA_ID.casefold()}
            or not profile.role.strip()
            or not profile.allowed_actions
            or any(not action.strip() for action in profile.allowed_actions)
        ):
            raise DelegationError("invalid or reserved agent identity or authority")
        with self._lock:
            if profile.agent_id in self._agents:
                raise DelegationError("agent identity already registered")
            # Do not publish an active profile if its audit record cannot be written.
            self._record("agent.registered", {
                "agent_id": profile.agent_id,
                "role": profile.role,
                "allowed_actions": sorted(profile.allowed_actions),
            })
            self._agents[profile.agent_id] = profile

    def assign(
        self,
        task_id: str,
        agent_id: str,
        purpose: str,
        actions: frozenset[str],
        resources: frozenset[str],
        lifetime: timedelta = timedelta(hours=1),
        now: datetime | None = None,
    ) -> AgentDelegation:
        instant = now or datetime.now(timezone.utc)
        if (
            not task_id.strip()
            or not purpose.strip()
            or not actions
            or not resources
            or any(not item.strip() for item in actions | resources)
        ):
            raise DelegationError("task id, purpose, actions and resources are required")
        if lifetime <= timedelta(0) or lifetime > self.max_task_lifetime:
            raise DelegationError("task lifetime exceeds OMEGA delegation limit")
        if instant.tzinfo is None or instant.utcoffset() is None:
            raise DelegationError("task time must be timezone-aware")

        with self._lock:
            profile = self._agents.get(agent_id)
            if profile is None or not profile.enabled:
                raise DelegationError("agent is unknown or disabled")
            if task_id in self._tasks:
                raise DelegationError("task id already exists")
            if not actions.issubset(profile.allowed_actions):
                raise DelegationError("requested actions exceed the agent's registered authority")

            capability = Capability(
                f"task:{task_id}", agent_id, actions, resources,
                instant + lifetime, OMEGA_ID,
            )
            delegation = AgentDelegation(task_id, agent_id, purpose, capability)
            # Serialize the uniqueness check, audit write and publication.
            self._record("agent.task.assigned", {
                "task_id": task_id,
                "agent_id": agent_id,
                "actions": sorted(actions),
                "resources": sorted(resources),
                "expires_at": capability.expires_at.isoformat(),
            })
            self._tasks[task_id] = delegation
            return delegation

    def revoke(self, task_id: str, reason: str) -> AgentDelegation:
        if not isinstance(reason, str) or not reason.strip():
            raise DelegationError("revocation reason is required")
        with self._lock:
            delegation = self._tasks.get(task_id)
            if delegation is None:
                raise DelegationError("unknown task")
            if delegation.state == "REVOKED":
                return delegation
            # Persistent revocation happens before the in-memory status update:
            # policy rejects the capability even if the subsequent audit append fails.
            self.revocations.revoke(delegation.capability.capability_id, reason)
            revoked = AgentDelegation(
                delegation.task_id, delegation.agent_id, delegation.purpose,
                delegation.capability, "REVOKED",
            )
            self._record("agent.task.revoked", {"task_id": task_id, "reason": reason})
            self._tasks[task_id] = revoked
            return revoked

    def get_task(self, task_id: str) -> AgentDelegation:
        with self._lock:
            try:
                return self._tasks[task_id]
            except KeyError as exc:
                raise DelegationError("unknown task") from exc

    def _record(self, event_type: str, payload: dict[str, object]) -> None:
        if self.audit is not None:
            self.audit.append(event_type, {"authority": OMEGA_ID, **payload})
