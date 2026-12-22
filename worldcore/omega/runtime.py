"""OMEGA's central security director and trusted orchestration entry point."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from datetime import timedelta
from typing import Any

from .audit import AuditLog
from .contracts import Capability, OperationRequest, PolicyResult
from .policy import PolicyEngine
from .revocation import RevocationRegistry
from .orchestration import AgentDelegation, AgentProfile, OmegaOrchestrator


@dataclass(frozen=True, slots=True)
class OmegaStatus:
    identity: str = "OMEGA-OMNISHIELD-GENESIS"
    role: str = "CENTRAL_SECURITY_DIRECTOR"
    operational_lifetime_years: int = 15
    g50_status: str = "G50_NOT_PROVEN"


class OmegaDirector:
    """Central security authority; agent administration is exposed only through this object.

    Its in-process control key is not a boundary against arbitrary code execution in the
    director's process. Keep this object in a trusted control-plane process and expose
    authenticated, operation-specific IPC to isolated workers.
    """

    def __init__(
        self,
        policy: PolicyEngine | None = None,
        *,
        revocations: RevocationRegistry | None = None,
        audit: AuditLog | None = None,
        state_database: str | Path | None = None,
        max_task_lifetime: timedelta = timedelta(hours=24),
    ) -> None:
        self.status = OmegaStatus()
        if policy is not None and revocations is not None:
            if policy.revocations is None:
                policy.revocations = revocations
            elif policy.revocations is not revocations:
                raise ValueError("OMEGA policy and orchestration must share one revocation registry")
        self.policy = policy or PolicyEngine(revocations=revocations)
        configured = (revocations is not None, state_database is not None)
        if configured[0] != configured[1]:
            raise ValueError("revocations and state_database must be configured together")
        self.__control_key: object | None = None
        self.__orchestrator: OmegaOrchestrator | None = None
        if revocations is not None and state_database is not None:
            self.__control_key = object()
            self.__orchestrator = OmegaOrchestrator(
                revocations, audit, state_database,
                control_key=self.__control_key,
                max_task_lifetime=max_task_lifetime,
            )

    def _orchestration(self) -> tuple[OmegaOrchestrator, object]:
        if self.__orchestrator is None or self.__control_key is None:
            raise RuntimeError("OMEGA orchestration is not configured")
        return self.__orchestrator, self.__control_key

    def register_agent(self, profile: AgentProfile) -> None:
        orchestrator, key = self._orchestration()
        orchestrator.register_agent(profile, _control_key=key)

    def assign(
        self, task_id: str, agent_id: str, purpose: str,
        actions: frozenset[str], resources: frozenset[str],
        lifetime: timedelta = timedelta(hours=1), now: Any = None,
    ) -> AgentDelegation:
        orchestrator, key = self._orchestration()
        return orchestrator.assign(
            task_id, agent_id, purpose, actions, resources, lifetime, now,
            _control_key=key,
        )

    def revoke(self, task_id: str, reason: str) -> AgentDelegation:
        orchestrator, key = self._orchestration()
        return orchestrator.revoke(task_id, reason, _control_key=key)

    def get_task(self, task_id: str) -> AgentDelegation:
        orchestrator, key = self._orchestration()
        return orchestrator.get_task(task_id, _control_key=key)

    def list_agents(self) -> tuple[AgentProfile, ...]:
        orchestrator, key = self._orchestration()
        return orchestrator.list_agents(_control_key=key)

    def assess(
        self, request: OperationRequest,
        capabilities: tuple[Capability, ...],
    ) -> PolicyResult:
        return self.policy.assess(request, capabilities)

    def observe(self, event: dict[str, object]) -> dict[str, object]:
        return {"accepted": True, "event_type": str(event.get("type", "unknown")),
                "authority": self.status.identity}

    def propose(self, change: dict[str, object]) -> dict[str, object]:
        return {"state": "PROPOSED", "change": change,
                "approval_required": True, "authority": self.status.identity}
