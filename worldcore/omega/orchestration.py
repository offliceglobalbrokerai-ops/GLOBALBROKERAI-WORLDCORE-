"""OMEGA-controlled, durable agent directory and bounded task delegation."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from threading import RLock
from typing import Any

from .audit import AuditLog
from .contracts import Capability
from .revocation import RevocationRegistry

OMEGA_ID = "OMEGA-OMNISHIELD-GENESIS"
_SCHEMA_VERSION = 1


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
    """Durable orchestration primitive; every control operation requires its director key.

    The key is an in-process capability boundary, not a sandbox against hostile Python
    code with arbitrary execution in this same process. Production deployments must keep
    the director in a trusted process and expose only authenticated, narrow IPC methods.
    """

    def __init__(
        self,
        revocations: RevocationRegistry,
        audit: AuditLog | None,
        state_database: str | Path,
        *,
        control_key: object,
        max_task_lifetime: timedelta = timedelta(hours=24),
    ) -> None:
        if control_key is None:
            raise ValueError("trusted OMEGA control key is required")
        if max_task_lifetime <= timedelta(0) or max_task_lifetime > timedelta(hours=24):
            raise ValueError("task lifetime must be positive and no longer than 24 hours")
        self.revocations = revocations
        self.audit = audit
        self.max_task_lifetime = max_task_lifetime
        self._control_key = control_key
        self.database = str(state_database)
        if self.database == ":memory:":
            raise ValueError("durable OMEGA state database is required; in-memory state is not supported")
        if self.database.startswith("file:") and "mode=memory" in self.database:
            raise ValueError("shared in-memory SQLite databases are not supported for durable OMEGA state")
        self._agents: dict[str, AgentProfile] = {}
        self._tasks: dict[str, AgentDelegation] = {}
        self._lock = RLock()
        self._initialize_store()
        self._load_state()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database, timeout=15, isolation_level=None)
        connection.execute("PRAGMA busy_timeout=15000")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _initialize_store(self) -> None:
        with closing(self._connect()) as connection:
            integrity = connection.execute("PRAGMA quick_check").fetchall()
            if integrity != [("ok",)]:
                raise sqlite3.DatabaseError("OMEGA state database integrity check failed")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > _SCHEMA_VERSION:
                raise sqlite3.DatabaseError("OMEGA state database schema is newer than this runtime")
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS omega_agents (
                        agent_id TEXT PRIMARY KEY,
                        role TEXT NOT NULL,
                        allowed_actions_json TEXT NOT NULL,
                        enabled INTEGER NOT NULL CHECK(enabled IN (0, 1))
                    )
                """)
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS omega_tasks (
                        task_id TEXT PRIMARY KEY,
                        agent_id TEXT NOT NULL REFERENCES omega_agents(agent_id),
                        purpose TEXT NOT NULL,
                        capability_id TEXT NOT NULL UNIQUE,
                        actions_json TEXT NOT NULL,
                        resources_json TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        issuer TEXT NOT NULL,
                        state TEXT NOT NULL CHECK(state IN ('ACTIVE', 'REVOKED'))
                    )
                """)
                connection.execute(f"PRAGMA user_version={_SCHEMA_VERSION}")
                connection.execute("COMMIT")
            except Exception:
                connection.execute("ROLLBACK")
                raise

    def _load_state(self) -> None:
        with closing(self._connect()) as connection:
            agent_rows = connection.execute(
                "SELECT agent_id, role, allowed_actions_json, enabled FROM omega_agents"
            ).fetchall()
            task_rows = connection.execute("""
                SELECT task_id, agent_id, purpose, capability_id, actions_json,
                       resources_json, expires_at, issuer, state
                FROM omega_tasks
            """).fetchall()
        self._agents = {
            row[0]: AgentProfile(row[0], row[1], frozenset(json.loads(row[2])), bool(row[3]))
            for row in agent_rows
        }
        self._tasks = {}
        for row in task_rows:
            capability = Capability(
                row[3], row[1], frozenset(json.loads(row[4])),
                frozenset(json.loads(row[5])), datetime.fromisoformat(row[6]), row[7],
            )
            self._tasks[row[0]] = AgentDelegation(
                row[0], row[1], row[2], capability, row[8]
            )

    def _require_control(self, supplied: object) -> None:
        if supplied is not self._control_key:
            raise DelegationError("operation is restricted to the trusted OMEGA director")

    def _record(self, event_type: str, payload: dict[str, Any]) -> None:
        if self.audit is not None:
            self.audit.append(event_type, {"authority": OMEGA_ID, **payload})

    def register_agent(self, profile: AgentProfile, *, _control_key: object) -> None:
        self._require_control(_control_key)
        if (
            not isinstance(profile.agent_id, str)
            or not profile.agent_id.strip()
            or profile.agent_id.strip().casefold() in {"omega", OMEGA_ID.casefold()}
            or not isinstance(profile.role, str)
            or not profile.role.strip()
            or not isinstance(profile.enabled, bool)
            or not profile.allowed_actions
            or any(not isinstance(action, str) or not action.strip()
                   for action in profile.allowed_actions)
        ):
            raise DelegationError("invalid or reserved agent identity or authority")
        with self._lock:
            if profile.agent_id in self._agents:
                raise DelegationError("agent identity already registered")
            self._record("agent.registration.requested", {
                "agent_id": profile.agent_id,
                "role": profile.role,
                "allowed_actions": sorted(profile.allowed_actions),
            })
            with closing(self._connect()) as connection:
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        "INSERT INTO omega_agents(agent_id, role, allowed_actions_json, enabled) "
                        "VALUES (?, ?, ?, ?)",
                        (profile.agent_id, profile.role,
                         json.dumps(sorted(profile.allowed_actions)), int(profile.enabled)),
                    )
                    connection.execute("COMMIT")
                except sqlite3.IntegrityError as exc:
                    connection.execute("ROLLBACK")
                    raise DelegationError("agent identity already registered") from exc
                except Exception:
                    connection.execute("ROLLBACK")
                    raise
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
        *,
        _control_key: object,
    ) -> AgentDelegation:
        self._require_control(_control_key)
        instant = now or datetime.now(timezone.utc)
        if (
            not isinstance(task_id, str) or not task_id.strip()
            or not isinstance(purpose, str) or not purpose.strip()
            or not actions or not resources
            or any(not isinstance(item, str) or not item.strip()
                   for item in actions | resources)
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
            self._record("agent.task.assignment_requested", {
                "task_id": task_id, "agent_id": agent_id,
                "actions": sorted(actions), "resources": sorted(resources),
                "expires_at": capability.expires_at.isoformat(),
            })
            with closing(self._connect()) as connection:
                try:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        """INSERT INTO omega_tasks
                           (task_id, agent_id, purpose, capability_id, actions_json,
                            resources_json, expires_at, issuer, state)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE')""",
                        (task_id, agent_id, purpose, capability.capability_id,
                         json.dumps(sorted(actions)), json.dumps(sorted(resources)),
                         capability.expires_at.isoformat(), OMEGA_ID),
                    )
                    connection.execute("COMMIT")
                except sqlite3.IntegrityError as exc:
                    connection.execute("ROLLBACK")
                    raise DelegationError("task id already exists or agent is not persisted") from exc
                except Exception:
                    connection.execute("ROLLBACK")
                    raise
            self._tasks[task_id] = delegation
            return delegation

    def revoke(self, task_id: str, reason: str, *, _control_key: object) -> AgentDelegation:
        self._require_control(_control_key)
        if not isinstance(reason, str) or not reason.strip():
            raise DelegationError("revocation reason is required")
        with self._lock:
            delegation = self._tasks.get(task_id)
            if delegation is None:
                raise DelegationError("unknown task")
            if delegation.state == "REVOKED":
                return delegation
            self.revocations.revoke(delegation.capability.capability_id, reason)
            revoked = AgentDelegation(
                delegation.task_id, delegation.agent_id, delegation.purpose,
                delegation.capability, "REVOKED",
            )
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                try:
                    cursor = connection.execute(
                        "UPDATE omega_tasks SET state='REVOKED' WHERE task_id=? AND state='ACTIVE'",
                        (task_id,),
                    )
                    if cursor.rowcount != 1:
                        raise DelegationError("task state changed concurrently")
                    connection.execute("COMMIT")
                except Exception:
                    connection.execute("ROLLBACK")
                    raise
            self._tasks[task_id] = revoked
            self._record("agent.task.revoked", {"task_id": task_id, "reason": reason})
            return revoked

    def get_task(self, task_id: str, *, _control_key: object) -> AgentDelegation:
        self._require_control(_control_key)
        with self._lock:
            try:
                return self._tasks[task_id]
            except KeyError as exc:
                raise DelegationError("unknown task") from exc

    def list_agents(self, *, _control_key: object) -> tuple[AgentProfile, ...]:
        self._require_control(_control_key)
        with self._lock:
            return tuple(self._agents[key] for key in sorted(self._agents))
