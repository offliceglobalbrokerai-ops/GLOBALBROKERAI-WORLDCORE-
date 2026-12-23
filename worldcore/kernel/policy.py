"""Central policy decision point (PDP) for WORLDCORE.

Policies use exact scope matching and a small, data-only attribute matcher.
No policy text is executed. Decisions default to deny and explicit deny wins.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from worldcore.kernel.permissions import ModulePermissionService

_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,159}$")
_ACTION = re.compile(r"^[a-z][a-z0-9]*(?:[._:-][a-z0-9]+)*$")
_EFFECTS = {"allow", "deny"}


def _token(value: str, name: str) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ValueError(f"{name} must be a non-empty identifier")
    return value


def _action(value: str) -> str:
    if not isinstance(value, str) or len(value) > 160 or not _ACTION.fullmatch(value):
        raise ValueError("action must be a valid lowercase identifier")
    return value


@dataclass(frozen=True, slots=True)
class PolicyRequest:
    principal_id: str
    action: str
    resource_type: str
    resource_id: str
    module_id: str
    tenant_id: str | None = None
    attributes: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class PolicyDecision:
    allowed: bool
    effect: str
    reason: str
    obligations: tuple[str, ...]
    decision_id: int | None = None


class PolicyStore:
    """SQLite policy registry and decision journal."""

    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self.db() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS central_policy_rules (
                    rule_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    effect TEXT NOT NULL CHECK(effect IN ('allow','deny')),
                    principal_id TEXT,
                    action TEXT,
                    resource_type TEXT,
                    resource_id TEXT,
                    module_id TEXT,
                    tenant_id TEXT,
                    conditions_json TEXT NOT NULL DEFAULT '{}',
                    obligations_json TEXT NOT NULL DEFAULT '[]',
                    priority INTEGER NOT NULL DEFAULT 0,
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_by TEXT NOT NULL,
                    created_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_policy_rule_scope
                  ON central_policy_rules(enabled, action, principal_id, tenant_id);
                CREATE TABLE IF NOT EXISTS central_policy_decisions (
                    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    principal_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    module_id TEXT NOT NULL,
                    tenant_id TEXT,
                    effect TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    matched_rule_ids TEXT NOT NULL,
                    obligations_json TEXT NOT NULL,
                    occurred_at INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_policy_decisions_principal
                  ON central_policy_decisions(principal_id, decision_id DESC);
            """)
            columns = {
                row["name"] for row in connection.execute(
                    "PRAGMA table_info(central_policy_rules)"
                ).fetchall()
            }
            if "resource_id" not in columns:
                connection.execute(
                    "ALTER TABLE central_policy_rules ADD COLUMN resource_id TEXT"
                )

    def db(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        return connection

    def add_rule(
        self, *, name: str, effect: str, created_by: str,
        principal_id: str | None = None, action: str | None = None,
        resource_type: str | None = None, resource_id: str | None = None,
        module_id: str | None = None,
        tenant_id: str | None = None, conditions: Mapping[str, Any] | None = None,
        obligations: tuple[str, ...] | list[str] = (), priority: int = 0,
    ) -> int:
        if not isinstance(name, str) or not name.strip() or len(name) > 160:
            raise ValueError("rule name is required")
        if effect not in _EFFECTS:
            raise ValueError("effect must be allow or deny")
        _token(created_by, "created_by")
        if principal_id is not None: _token(principal_id, "principal_id")
        if tenant_id is not None: _token(tenant_id, "tenant_id")
        if module_id is not None: _token(module_id, "module_id")
        if action is not None: _action(action)
        if resource_type is not None: _action(resource_type)
        if resource_id is not None: _token(resource_id, "resource_id")
        if (
            isinstance(priority, bool) or not isinstance(priority, int)
            or not -100000 <= priority <= 100000
        ):
            raise ValueError("priority is outside the supported range")
        conditions = {} if conditions is None else dict(conditions)
        if len(conditions) > 32 or any(not isinstance(k, str) or len(k) > 80 for k in conditions):
            raise ValueError("conditions must contain at most 32 named attributes")
        if any(not isinstance(v, (str, int, float, bool, type(None))) for v in conditions.values()):
            raise ValueError("condition values must be scalar")
        if not isinstance(obligations, (list, tuple)) or len(obligations) > 32:
            raise ValueError("at most 32 obligations are allowed")
        clean_obligations = []
        for obligation in obligations:
            clean_obligations.append(_action(obligation))
        with self.db() as connection:
            cursor = connection.execute(
                """INSERT INTO central_policy_rules
                   (name,effect,principal_id,action,resource_type,resource_id,module_id,tenant_id,
                    conditions_json,obligations_json,priority,created_by,created_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (name.strip(), effect, principal_id, action, resource_type, resource_id,
                 module_id, tenant_id, json.dumps(conditions, sort_keys=True),
                 json.dumps(clean_obligations), priority, created_by, int(time.time())),
            )
            return int(cursor.lastrowid)

    def set_enabled(self, rule_id: int, enabled: bool) -> bool:
        if isinstance(rule_id, bool) or not isinstance(rule_id, int) or rule_id <= 0:
            raise ValueError("rule_id must be positive")
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be boolean")
        with self.db() as connection:
            cursor = connection.execute(
                "UPDATE central_policy_rules SET enabled=? WHERE rule_id=?",
                (int(enabled), rule_id),
            )
            return cursor.rowcount == 1

    def has_enabled_rules(self) -> bool:
        with self.db() as connection:
            row = connection.execute(
                "SELECT 1 FROM central_policy_rules WHERE enabled=1 LIMIT 1"
            ).fetchone()
            return row is not None

    def rules(self) -> list[dict[str, Any]]:
        with self.db() as connection:
            return [dict(row) for row in connection.execute(
                "SELECT * FROM central_policy_rules WHERE enabled=1 ORDER BY priority DESC,rule_id"
            ).fetchall()]

    def record_decision(
        self, request: PolicyRequest, decision: PolicyDecision, matched: list[int]
    ) -> int:
        with self.db() as connection:
            cursor = connection.execute(
                """INSERT INTO central_policy_decisions
                   (principal_id,action,resource_type,resource_id,module_id,tenant_id,
                    effect,reason,matched_rule_ids,obligations_json,occurred_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (request.principal_id, request.action, request.resource_type, request.resource_id,
                 request.module_id, request.tenant_id, decision.effect, decision.reason,
                 json.dumps(matched), json.dumps(list(decision.obligations)), int(time.time())),
            )
            return int(cursor.lastrowid)

    def decisions(self, principal_id: str, limit: int = 100) -> list[dict[str, Any]]:
        _token(principal_id, "principal_id")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        with self.db() as connection:
            return [dict(row) for row in connection.execute(
                """SELECT * FROM central_policy_decisions
                   WHERE principal_id=? ORDER BY decision_id DESC LIMIT ?""",
                (principal_id, limit),
            ).fetchall()]


class CentralPolicyDecisionService:
    """Combines exact-scope policy rules and optional capability grants."""

    def __init__(self, store: PolicyStore, permissions: ModulePermissionService | None = None):
        self.store = store
        self.permissions = permissions

    @property
    def is_configured(self) -> bool:
        """True when at least one active rule activates central policy enforcement."""
        return self.store.has_enabled_rules()

    @staticmethod
    def _matches(rule: Mapping[str, Any], request: PolicyRequest) -> bool:
        for key, actual in (
            ("principal_id", request.principal_id), ("action", request.action),
            ("resource_type", request.resource_type), ("resource_id", request.resource_id),
            ("module_id", request.module_id),
            ("tenant_id", request.tenant_id),
        ):
            expected = rule.get(key)
            if expected is not None and expected != actual:
                return False
        conditions = json.loads(rule["conditions_json"])
        attributes = dict(request.attributes or {})
        return all(attributes.get(key) == value for key, value in conditions.items())

    def evaluate(self, request: PolicyRequest, *, record: bool = True) -> PolicyDecision:
        try:
            _token(request.principal_id, "principal_id")
            _action(request.action)
            _action(request.resource_type)
            _token(request.resource_id, "resource_id")
            _token(request.module_id, "module_id")
            if request.tenant_id is not None: _token(request.tenant_id, "tenant_id")
            if request.attributes is not None and not isinstance(request.attributes, Mapping):
                raise ValueError("attributes must be a mapping")
            rules = [r for r in self.store.rules() if self._matches(r, request)]
            denies = [r for r in rules if r["effect"] == "deny"]
            allows = [r for r in rules if r["effect"] == "allow"]
            if denies:
                decision = PolicyDecision(False, "deny", "explicit_deny", ())
                matched = [int(r["rule_id"]) for r in denies]
            elif not allows:
                decision = PolicyDecision(False, "deny", "no_matching_allow_rule", ())
                matched = []
            else:
                obligations = tuple(sorted({
                    item for rule in allows
                    for item in json.loads(rule["obligations_json"])
                }))
                if self.permissions is not None and not self.permissions.is_allowed(
                    module_id=request.module_id, principal_id=request.principal_id,
                    capability=request.action, tenant_id=request.tenant_id,
                ):
                    decision = PolicyDecision(
                        False, "deny", "capability_grant_missing", obligations
                    )
                else:
                    decision = PolicyDecision(
                        True, "allow", "policy_and_capability_allow", obligations
                    )
                matched = [int(r["rule_id"]) for r in allows]
        except (AttributeError, TypeError, ValueError, KeyError, json.JSONDecodeError):
            decision = PolicyDecision(False, "deny", "invalid_request_or_policy", ())
            matched = []
        if record:
            try:
                decision_id = self.store.record_decision(request, decision, matched)
                decision = PolicyDecision(decision.allowed, decision.effect, decision.reason,
                                          decision.obligations, decision_id)
            except Exception:
                # If decision journaling fails for any reason, do not return an allow decision.
                decision = PolicyDecision(False, "deny", "decision_audit_unavailable", ())
        return decision

    def require(self, request: PolicyRequest) -> PolicyDecision:
        decision = self.evaluate(request)
        if not decision.allowed:
            raise PermissionError(f"Policy denied: {decision.reason}")
        return decision
