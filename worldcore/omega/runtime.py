"""OMEGA's central security director and trusted orchestration entry point."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .audit import AuditLog
from .contracts import Capability, OperationRequest, PolicyResult
from .policy import PolicyEngine
from .revocation import RevocationRegistry
from .orchestration import AgentDelegation, AgentProfile, DelegationError, OmegaOrchestrator
from .supervisor import AgentProcessSupervisor, WorkerLaunch, WorkerLimits, WorkerStatus
from .credentials import AgentCredentialStore, CredentialStoreError
from .ipc import AgentIPCServer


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
        worker_state_directory: str | Path | None = None,
        allowed_worker_executables: tuple[str | Path, ...] = (),
        credential_database: str | Path | None = None,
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
        if (credential_database is not None or worker_state_directory is not None) and not all(configured):
            raise ValueError("credentials and worker supervision require configured OMEGA orchestration")
        self.__control_key: object | None = None
        self.__orchestrator: OmegaOrchestrator | None = None
        self.__supervisor: AgentProcessSupervisor | None = None
        self.__credentials: AgentCredentialStore | None = None
        self.__ipc_server: AgentIPCServer | None = None
        if credential_database is not None:
            audit_callback = None if audit is None else lambda event, payload: audit.append(event, payload)
            self.__credentials = AgentCredentialStore(credential_database, audit=audit_callback)
        if revocations is not None and state_database is not None:
            self.__control_key = object()
            self.__orchestrator = OmegaOrchestrator(
                revocations, audit, state_database,
                control_key=self.__control_key,
                max_task_lifetime=max_task_lifetime,
            )
        if worker_state_directory is not None:
            if not allowed_worker_executables:
                raise ValueError("worker executable allowlist is required when configuring the supervisor")
            audit_callback = None if audit is None else lambda event, payload: audit.append(event, payload)
            self.__supervisor = AgentProcessSupervisor(
                worker_state_directory, allowed_worker_executables, audit=audit_callback,
            )
        elif allowed_worker_executables:
            raise ValueError("worker_state_directory is required with an executable allowlist")

    def attach_ipc_server(self, server: AgentIPCServer) -> None:
        """Attach the trusted in-process IPC endpoint for live key updates."""
        if not isinstance(server, AgentIPCServer):
            raise TypeError("server must be an AgentIPCServer")
        if self.__credentials is not None:
            for profile in self.list_agents():
                if not profile.enabled:
                    server.revoke_agent(profile.agent_id)
                    continue
                try:
                    server.set_credential(profile.agent_id, self.__credentials.get(profile.agent_id))
                except CredentialStoreError:
                    server.revoke_agent(profile.agent_id)
        self.__ipc_server = server

    def _credential_store(self) -> AgentCredentialStore:
        if self.__credentials is None:
            raise RuntimeError("OMEGA credential store is not configured")
        return self.__credentials

    def _require_enabled_agent(self, agent_id: str) -> None:
        profile = next((item for item in self.list_agents() if item.agent_id == agent_id), None)
        if profile is None or not profile.enabled:
            raise PermissionError("OMEGA refuses credentials for an unknown or disabled agent")

    def issue_agent_credential(self, agent_id: str) -> bytes:
        self._require_enabled_agent(agent_id)
        credential = self._credential_store().issue(agent_id)
        if self.__ipc_server is not None:
            self.__ipc_server.set_credential(agent_id, credential)
        return credential

    def get_agent_credential(self, agent_id: str) -> bytes:
        self._require_enabled_agent(agent_id)
        return self._credential_store().get(agent_id)

    def rotate_agent_credential(self, agent_id: str) -> bytes:
        self._require_enabled_agent(agent_id)
        credential = self._credential_store().rotate(agent_id)
        if self.__ipc_server is not None:
            self.__ipc_server.set_credential(agent_id, credential)
        return credential

    def revoke_agent_credential(self, agent_id: str) -> None:
        self._credential_store().revoke(agent_id)
        if self.__ipc_server is not None:
            self.__ipc_server.revoke_agent(agent_id)
        if self.__supervisor is not None:
            try:
                status = self.__supervisor.status(agent_id)
            except KeyError:
                status = None
            if status is not None and status.running:
                self.__supervisor.stop(agent_id)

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
        original = self.get_task(task_id)
        try:
            return orchestrator.revoke(task_id, reason, _control_key=key)
        finally:
            # Even if audit persistence raises after the revocation transaction,
            # terminate the worker whenever the durable revocation is visible.
            if (
                self.__supervisor is not None
                and self.policy.revocations is not None
                and self.policy.revocations.is_revoked(original.capability.capability_id)
            ):
                try:
                    status = self.__supervisor.status(original.agent_id)
                except KeyError:
                    status = None
                if status is not None and status.running:
                    self.__supervisor.stop(original.agent_id)

    def get_task(self, task_id: str) -> AgentDelegation:
        orchestrator, key = self._orchestration()
        return orchestrator.get_task(task_id, _control_key=key)

    def list_agents(self) -> tuple[AgentProfile, ...]:
        orchestrator, key = self._orchestration()
        return orchestrator.list_agents(_control_key=key)


    def start_worker(
        self,
        task_id: str,
        executable: str,
        arguments: tuple[str, ...] = (),
        *,
        environment: dict[str, str] | None = None,
        limits: WorkerLimits = WorkerLimits(),
    ) -> WorkerStatus:
        """Launch the registered agent assigned to an active OMEGA task."""
        if self.__supervisor is None:
            raise RuntimeError("OMEGA process supervisor is not configured")
        try:
            delegation = self.get_task(task_id)
        except DelegationError as exc:
            if str(exc) == "unknown task":
                raise KeyError(task_id) from None
            raise
        if delegation.state != "ACTIVE":
            raise PermissionError("OMEGA refuses to launch a worker for an inactive task")
        if "process.start" not in delegation.capability.actions:
            raise PermissionError("OMEGA requires an explicit process.start delegation")
        if delegation.capability.expires_at <= datetime.now(timezone.utc):
            raise PermissionError("OMEGA refuses to launch a worker for an expired delegation")
        revocations = self.policy.revocations
        if revocations is not None and revocations.is_revoked(delegation.capability.capability_id):
            raise PermissionError("OMEGA refuses to launch a worker with a revoked capability")
        profiles = {profile.agent_id: profile for profile in self.list_agents()}
        profile = profiles.get(delegation.agent_id)
        if profile is None or not profile.enabled:
            raise PermissionError("OMEGA refuses to launch an unknown or disabled agent")
        return self.__supervisor.start(WorkerLaunch(
            delegation.agent_id, executable, arguments, environment, limits,
        ))

    def stop_worker(self, agent_id: str, *, grace_seconds: float = 2.0) -> WorkerStatus:
        if self.__supervisor is None:
            raise RuntimeError("OMEGA process supervisor is not configured")
        return self.__supervisor.stop(agent_id, grace_seconds=grace_seconds)

    def worker_status(self, agent_id: str) -> WorkerStatus:
        if self.__supervisor is None:
            raise RuntimeError("OMEGA process supervisor is not configured")
        return self.__supervisor.status(agent_id)

    def stop_all_workers(self) -> tuple[WorkerStatus, ...]:
        if self.__supervisor is None:
            return ()
        return self.__supervisor.stop_all()

    def close(self) -> None:
        """Stop all managed workers during an orderly OMEGA shutdown."""
        if self.__supervisor is not None:
            self.__supervisor.close()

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
