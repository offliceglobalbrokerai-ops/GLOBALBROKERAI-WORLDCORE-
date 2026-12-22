"""OMEGA-controlled agent directory and bounded task delegation."""
from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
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
    def __init__(self, revocations: RevocationRegistry, audit: AuditLog | None = None,
                 max_task_lifetime: timedelta = timedelta(hours=24)) -> None:
        if max_task_lifetime <= timedelta(0) or max_task_lifetime > timedelta(hours=24):
            raise ValueError("task lifetime must be positive and no longer than 24 hours")
        self.revocations = revocations; self.audit = audit; self.max_task_lifetime = max_task_lifetime
        self._agents: dict[str, AgentProfile] = {}; self._tasks: dict[str, AgentDelegation] = {}

    def register_agent(self, profile: AgentProfile) -> None:
        if profile.agent_id == OMEGA_ID or not profile.agent_id.strip() or not profile.role.strip():
            raise DelegationError("invalid or reserved agent identity")
        if profile.agent_id in self._agents:
            raise DelegationError("agent identity already registered")
        self._agents[profile.agent_id] = profile
        self._record("agent.registered", {"agent_id": profile.agent_id, "role": profile.role})

    def assign(self, task_id: str, agent_id: str, purpose: str, actions: frozenset[str],
               resources: frozenset[str], lifetime: timedelta = timedelta(hours=1),
               now: datetime | None = None) -> AgentDelegation:
        instant = now or datetime.now(timezone.utc)
        profile = self._agents.get(agent_id)
        if profile is None or not profile.enabled:
            raise DelegationError("agent is unknown or disabled")
        if not task_id.strip() or not purpose.strip() or not actions or not resources:
            raise DelegationError("task id, purpose, actions and resources are required")
        if task_id in self._tasks:
            raise DelegationError("task id already exists")
        if not actions.issubset(profile.allowed_actions):
            raise DelegationError("requested actions exceed the agent's registered authority")
        if lifetime <= timedelta(0) or lifetime > self.max_task_lifetime:
            raise DelegationError("task lifetime exceeds OMEGA delegation limit")
        if instant.tzinfo is None:
            raise DelegationError("task time must be timezone-aware")
        capability = Capability(f"task:{task_id}", agent_id, actions, resources,
                                instant + lifetime, OMEGA_ID)
        delegation = AgentDelegation(task_id, agent_id, purpose, capability)
        self._tasks[task_id] = delegation
        self._record("agent.task.assigned", {"task_id": task_id, "agent_id": agent_id,
                                             "actions": sorted(actions), "resources": sorted(resources),
                                             "expires_at": capability.expires_at.isoformat()})
        return delegation

    def revoke(self, task_id: str, reason: str) -> AgentDelegation:
        delegation = self._tasks.get(task_id)
        if delegation is None:
            raise DelegationError("unknown task")
        if delegation.state == "REVOKED":
            return delegation
        self.revocations.revoke(delegation.capability.capability_id, reason)
        revoked = AgentDelegation(delegation.task_id, delegation.agent_id, delegation.purpose,
                                  delegation.capability, "REVOKED")
        self._tasks[task_id] = revoked
        self._record("agent.task.revoked", {"task_id": task_id, "reason": reason})
        return revoked

    def get_task(self, task_id: str) -> AgentDelegation:
        return self._tasks[task_id]

    def _record(self, event_type: str, payload: dict[str, object]) -> None:
        if self.audit is not None:
            self.audit.append(event_type, {"authority": OMEGA_ID, **payload})
