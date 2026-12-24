"""Deterministic, side-effect-free pre-action impact assessment for OMNIOGEN."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, ClassVar, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class ImpactPlan(BaseModel):
    MAX_CONTEXT_BYTES: ClassVar[int] = 65_536
    MAX_CONTEXT_DEPTH: ClassVar[int] = 12
    MAX_CONTEXT_NODES: ClassVar[int] = 2_000

    mission_id: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=1, max_length=200)
    target: str = Field(min_length=1, max_length=500)
    capability: str = Field(min_length=1, max_length=128)
    estimated_steps: int = Field(default=1, ge=1, le=1000)
    estimated_cost_units: int = Field(default=0, ge=0, le=1_000_000)
    estimated_impact_units: int = Field(default=0, ge=0, le=1_000_000)
    reversibility: Literal["reversible", "partially_reversible", "irreversible"] = "reversible"
    external_side_effect: bool = False
    data_sensitivity: Literal["public", "internal", "confidential", "restricted"] = "internal"
    context: dict[str, Any] = Field(default_factory=dict)

    def __init__(self, **data: Any) -> None:
        super().__init__(**data)
        self._validate_context_limits()

    def _validate_context_limits(self) -> None:
        if len(self.context) > 30:
            raise ValueError("Impact Preview context cannot contain more than 30 top-level keys")

        nodes = 0

        def inspect(value: Any, depth: int) -> None:
            nonlocal nodes
            nodes += 1
            if nodes > self.MAX_CONTEXT_NODES:
                raise ValueError("Impact Preview context exceeds the 2000-node limit")
            if depth > self.MAX_CONTEXT_DEPTH:
                raise ValueError("Impact Preview context exceeds the 12-level depth limit")
            if isinstance(value, dict):
                for key, child in value.items():
                    if not isinstance(key, str):
                        raise ValueError("Impact Preview context object keys must be strings")
                    inspect(child, depth + 1)
            elif isinstance(value, list):
                for child in value:
                    inspect(child, depth + 1)
            elif value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError("Impact Preview context must contain JSON-compatible values")

        inspect(self.context, 0)
        try:
            encoded = json.dumps(
                self.context, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            ).encode("utf-8")
        except (TypeError, ValueError, UnicodeError) as exc:
            raise ValueError("Impact Preview context must be valid JSON") from exc
        if len(encoded) > self.MAX_CONTEXT_BYTES:
            raise ValueError("Impact Preview context exceeds the 65536-byte limit")


class DependencyGraph:
    """Bounded deterministic dependency analysis supplied with an ImpactPlan."""

    MAX_NODES = 100
    MAX_EDGES = 300

    @classmethod
    def analyze(cls, raw: Any, target: str) -> dict[str, Any]:
        empty = {"nodes": [], "edges": [], "changed_node": None, "upstream": [],
                 "downstream": [], "affected_nodes": [], "critical_path": []}
        if raw is None:
            return {"status": "not_provided", **empty, "warnings": ["dependency_graph_not_supplied"]}
        if not isinstance(raw, dict):
            return {"status": "invalid", **empty, "warnings": ["dependency_graph_must_be_object"]}
        ns, es = raw.get("nodes"), raw.get("edges")
        if not isinstance(ns, list) or not isinstance(es, list) or len(ns) > cls.MAX_NODES or len(es) > cls.MAX_EDGES:
            return {"status": "invalid", **empty, "warnings": ["dependency_graph_shape_or_limit_invalid"]}
        nodes: dict[str, dict[str, Any]] = {}
        for item in ns:
            if not isinstance(item, dict):
                return {"status": "invalid", **empty, "warnings": ["dependency_node_must_be_object"]}
            key, label = item.get("id"), item.get("label", item.get("id"))
            kind, criticality = item.get("kind", "service"), item.get("criticality", "medium")
            if (not isinstance(key, str) or not key or len(key) > 100 or key in nodes
                    or not isinstance(label, str) or len(label) > 200
                    or not isinstance(kind, str) or kind not in {"service", "module", "plugin", "data", "external", "workflow"}
                    or not isinstance(criticality, str) or criticality not in {"low", "medium", "high", "critical"}):
                return {"status": "invalid", **empty, "warnings": ["dependency_node_fields_invalid"]}
            nodes[key] = {"id": key, "label": label, "kind": kind, "criticality": criticality}
        edges: list[dict[str, str]] = []
        outgoing = {key: [] for key in nodes}
        incoming = {key: [] for key in nodes}
        for item in es:
            if not isinstance(item, dict):
                return {"status": "invalid", **empty, "warnings": ["dependency_edge_must_be_object"]}
            src, dst, rel = item.get("source"), item.get("target"), item.get("relation", "depends_on")
            if (not isinstance(src, str) or not isinstance(dst, str) or not isinstance(rel, str)
                    or src not in nodes or dst not in nodes or src == dst
                    or rel not in {"depends_on", "calls", "reads", "writes", "publishes_to"}):
                return {"status": "invalid", **empty, "warnings": ["dependency_edge_reference_invalid"]}
            edges.append({"source": src, "target": dst, "relation": rel})
            outgoing[src].append(dst)
            incoming[dst].append(src)
        changed = target if target in nodes else None
        if changed is None:
            matches = [key for key, node in nodes.items() if node["label"].casefold() == target.casefold()]
            changed = matches[0] if len(matches) == 1 else None
        if changed is None:
            return {"status": "target_not_in_graph", "nodes": list(nodes.values()), "edges": edges,
                    "changed_node": None, "upstream": [], "downstream": [],
                    "affected_nodes": [], "critical_path": [],
                    "warnings": ["target_not_found_in_dependency_graph"]}

        def walk(adjacency: dict[str, list[str]]) -> list[str]:
            seen: set[str] = set()
            queue, ordered = list(adjacency[changed]), []
            while queue:
                current = queue.pop(0)
                if current in seen or current == changed:
                    continue
                seen.add(current)
                ordered.append(current)
                queue.extend(adjacency[current])
            return ordered

        upstream, downstream = walk(incoming), walk(outgoing)
        affected = [changed, *downstream]
        critical = [key for key in downstream if nodes[key]["criticality"] in {"high", "critical"}]
        indegree = {key: len(incoming[key]) for key in nodes}
        queue = [key for key, degree in indegree.items() if degree == 0]
        visited = 0
        while queue:
            current = queue.pop(0)
            visited += 1
            for child in outgoing[current]:
                indegree[child] -= 1
                if indegree[child] == 0:
                    queue.append(child)
        warnings = ["dependency_graph_contains_cycle"] if visited != len(nodes) else []
        return {"status": "analyzed", "nodes": list(nodes.values()), "edges": edges,
                "changed_node": changed, "upstream": upstream, "downstream": downstream,
                "affected_nodes": affected, "critical_path": critical, "warnings": warnings}


class ImpactPreview:
    """Pure policy evaluation. It never dispatches actions or consumes mission budgets."""

    HIGH_IMPACT = 50
    CRITICAL_ACTIONS = {"financial_transfer", "credential_export", "security_disable", "mass_delete"}
    ACTION_CAPABILITIES = {
        "ai.task.execute": "ai.execute",
        "files.read": "files.read",
        "files.write": "files.write",
        "calendar.read": "calendar.read",
        "calendar.write": "calendar.write",
        "email.read": "email.read",
        "email.send": "email.send",
        "plugin.invoke": "plugin.invoke",
    }

    @staticmethod
    def assess(
        plan: ImpactPlan,
        mission: dict[str, Any] | None,
        available_providers: tuple[str, ...] | list[str] | None = None,
    ) -> dict[str, Any]:
        reasons: list[str] = []
        risk_factors: list[str] = []
        mitigations: list[str] = []
        risk_points = 0
        if len(plan.context) > 30:
            reasons.append("context_key_limit_exceeded")
        if mission is None:
            reasons.append("mission_not_found_or_out_of_scope")
        else:
            if mission.get("status") != "active":
                reasons.append("mission_not_active")
            try:
                expiry = datetime.fromisoformat(str(mission["expires_at"]))
                if expiry.tzinfo is None or expiry <= datetime.now(timezone.utc):
                    reasons.append("mission_expired")
            except (KeyError, ValueError, TypeError):
                reasons.append("mission_expiry_invalid")
            if plan.capability not in mission.get("capabilities", []):
                reasons.append("capability_not_in_mission")
            required_capability = ImpactPreview.ACTION_CAPABILITIES.get(plan.action)
            if required_capability is None:
                reasons.append("action_not_supported_by_generic_preview")
            elif required_capability != plan.capability:
                reasons.append("action_capability_mismatch")
            if plan.action in mission.get("forbidden_actions", []):
                reasons.append("action_explicitly_forbidden")
            if mission.get("used_steps", 0) + plan.estimated_steps > mission.get("max_steps", 0):
                reasons.append("step_budget_exceeded")
            if mission.get("used_cost_units", 0) + plan.estimated_cost_units > mission.get("max_cost_units", 0):
                reasons.append("cost_budget_exceeded")
            if mission.get("used_impact_units", 0) + plan.estimated_impact_units > mission.get("max_impact_units", 0):
                reasons.append("impact_budget_exceeded")
        if plan.action == "ai.task.execute" and available_providers is not None:
            provider_name = plan.target.partition(":")[0]
            if provider_name not in available_providers:
                reasons.append("provider_not_available")
        if plan.action in ImpactPreview.CRITICAL_ACTIONS:
            reasons.append("critical_action_requires_separate_specialized_workflow")
        if plan.reversibility == "irreversible":
            risk_factors.append("irreversible_action")
            risk_points += 4
            mitigations.append("Vyžádat výslovné lidské schválení a ověřený plán obnovy.")
        elif plan.reversibility == "partially_reversible":
            risk_factors.append("partially_reversible_action")
            risk_points += 2
            mitigations.append("Připravit a ověřit kompenzační postup.")
        if plan.external_side_effect:
            risk_factors.append("external_side_effect")
            risk_points += 3
            mitigations.append("Omezit cílový systém a vyžádat schválení před externím účinkem.")
        if plan.data_sensitivity == "confidential":
            risk_factors.append("confidential_data")
            risk_points += 2
            mitigations.append("Minimalizovat přenášená data a ověřit oprávnění příjemce.")
        elif plan.data_sensitivity == "restricted":
            risk_factors.append("restricted_data")
            risk_points += 4
            mitigations.append("Vyžadovat samostatnou kontrolu přístupu a schválení správce.")
        if plan.estimated_impact_units >= ImpactPreview.HIGH_IMPACT:
            risk_factors.append("high_estimated_impact")
            risk_points += 2
            mitigations.append("Rozdělit změnu na menší kroky a zkontrolovat rozsah dopadu.")
        if plan.estimated_cost_units >= 100:
            risk_factors.append("high_estimated_cost")
            risk_points += 1
            mitigations.append("Ověřit nákladový limit a potvrdit odhad před spuštěním.")
        if risk_points >= 6:
            risk = "critical"
        elif risk_points >= 3:
            risk = "high"
        elif risk_points >= 1:
            risk = "medium"
        else:
            risk = "low"
        approval_required = risk in {"medium", "high", "critical"}
        reason_mitigations = {
            "mission_not_found_or_out_of_scope": "Vyber kontrakt patřící do stejné instalace nebo organizace.",
            "mission_not_active": "Aktivuj nový kontrakt nebo požádej správce o kontrolu jeho stavu.",
            "mission_expired": "Vytvoř nový kontrakt s platnou dobou účinnosti.",
            "mission_expiry_invalid": "Oprav datum expirace kontraktu a znovu jej ověř.",
            "capability_not_in_mission": "Doplň požadovanou schopnost do kontraktu až po samostatném schválení rozsahu.",
            "action_capability_mismatch": "Použij schopnost odpovídající typu akce.",
            "action_not_supported_by_generic_preview": "Použij výslovně podporovaný adaptér pro daný typ akce.",
            "provider_not_available": "Vyber poskytovatele, který je aktuálně registrován v AI runtime.",
            "context_key_limit_exceeded": "Omez doplňující kontext plánu na nejvýše 30 položek.",
            "action_explicitly_forbidden": "Neměň zákaz automaticky; vyžádej nové posouzení účelu a oprávnění.",
            "step_budget_exceeded": "Sniž počet kroků nebo vytvoř nový kontrakt s výslovně schváleným limitem.",
            "cost_budget_exceeded": "Sniž odhad nákladů nebo požádej o nové schválení rozpočtu.",
            "impact_budget_exceeded": "Zmenši rozsah dopadu nebo požádej o nové schválení limitu.",
            "critical_action_requires_separate_specialized_workflow": "Tuto operaci proveď pouze přes samostatný specializovaný a ověřený workflow.",
        }
        for reason in reasons:
            mitigation = reason_mitigations.get(reason)
            if mitigation and mitigation not in mitigations:
                mitigations.append(mitigation)
        if reasons:
            decision = "block"
        elif approval_required:
            decision = "approval_required"
        else:
            decision = "allow"
        if not mitigations and decision == "allow":
            mitigations.append("Bez dodatečné mitigace podle zadaných údajů; před provedením znovu ověřit kontrakt.")
        dependency_graph = DependencyGraph.analyze(plan.context.get("dependency_graph"), plan.target)
        if dependency_graph["status"] == "target_not_in_graph":
            reasons.append("dependency_graph_target_missing")
            mitigations.append("Doplň do grafu přesný cílový uzel nebo oprav identifikátor cíle.")
            decision = "block"
        elif dependency_graph["status"] == "invalid":
            reasons.append("dependency_graph_invalid")
            mitigations.append("Oprav uzly a vazby grafu; každá hrana musí odkazovat na existující dva různé uzly.")
            decision = "block"
        elif dependency_graph["status"] == "analyzed":
            critical_count = len(dependency_graph["critical_path"])
            if critical_count:
                risk_factors.append("critical_dependency_affected")
                risk_points += min(critical_count * 2, 6)
                mitigations.append("Ověřit dopad na kritické závislosti a připravit plán obnovy.")
            if "dependency_graph_contains_cycle" in dependency_graph["warnings"]:
                risk_factors.append("dependency_cycle_detected")
                risk_points += 2
                mitigations.append("Prověřit cyklické vazby; automatický odhad pořadí dopadu není v tomto grafu jednoznačný.")
            if len(dependency_graph["downstream"]) >= 5:
                risk_factors.append("wide_dependency_blast_radius")
                risk_points += 2
                mitigations.append("Rozdělit změnu a ověřit navazující služby po jednotlivých krocích.")
            risk = "critical" if risk_points >= 6 else "high" if risk_points >= 3 else "medium" if risk_points >= 1 else "low"
            approval_required = risk in {"medium", "high", "critical"}
            decision = "block" if reasons else "approval_required" if approval_required else "allow"
        return {
            "decision": decision,
            "risk": risk,
            "risk_points": risk_points,
            "risk_factors": risk_factors,
            "approval_required": approval_required,
            "reasons": reasons,
            "mitigations": mitigations,
            "mission_id": plan.mission_id,
            "action": plan.action,
            "target": plan.target,
            "estimated_steps": plan.estimated_steps,
            "estimated_cost_units": plan.estimated_cost_units,
            "estimated_impact_units": plan.estimated_impact_units,
            "budget_snapshot": ({
                "steps": {
                    "used": int(mission.get("used_steps", 0)),
                    "maximum": int(mission.get("max_steps", 0)),
                    "remaining": max(0, int(mission.get("max_steps", 0)) - int(mission.get("used_steps", 0))),
                    "requested": plan.estimated_steps,
                },
                "cost": {
                    "used": int(mission.get("used_cost_units", 0)),
                    "maximum": int(mission.get("max_cost_units", 0)),
                    "remaining": max(0, int(mission.get("max_cost_units", 0)) - int(mission.get("used_cost_units", 0))),
                    "requested": plan.estimated_cost_units,
                },
                "impact": {
                    "used": int(mission.get("used_impact_units", 0)),
                    "maximum": int(mission.get("max_impact_units", 0)),
                    "remaining": max(0, int(mission.get("max_impact_units", 0)) - int(mission.get("used_impact_units", 0))),
                    "requested": plan.estimated_impact_units,
                },
            } if mission is not None else None),
            "dependency_graph": dependency_graph,
            "approval_policy": {
                "medium_risk_or_higher_requires_human_approval": True,
                "risk_thresholds": {"low": "0", "medium": "1-2", "high": "3-5", "critical": "6+"},
                "approval_window_minutes": 15,
            },
            "budget_consumed": False,
            "execution_started": False,
            "model": "deterministic-rules-v1",
        }



class ImpactDecision(BaseModel):
    decision: Literal["approved", "rejected"]


class ImpactApprovalStore:
    """Persists exact-plan approval decisions and prevents approval replay across plans/tenants."""

    def __init__(self, database_path: str | Path) -> None:
        self.path = str(database_path)
        if self.path != ":memory:":
            Path(self.path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS omniogen_impact_previews (
                    preview_id TEXT PRIMARY KEY,
                    tenant_id TEXT,
                    mission_id TEXT NOT NULL,
                    plan_hash TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    approval_status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    requested_by TEXT NOT NULL,
                    decided_by TEXT
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def plan_hash(plan: ImpactPlan) -> str:
        canonical = json.dumps(plan.dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def save_preview(self, plan: ImpactPlan, result: dict[str, Any], *, tenant_id: str | None, actor_id: str) -> dict[str, Any]:
        preview_id = str(uuid4())
        now = datetime.now(timezone.utc)
        approval_status = "pending" if result["approval_required"] and not result["reasons"] else "not_required"
        expires_at = now + timedelta(minutes=15)
        plan_data = plan.dict()
        context_json = json.dumps(plan_data.get("context", {}), sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
        plan_data["context"] = {
            "context_sha256": hashlib.sha256(context_json.encode("utf-8")).hexdigest()
        } if plan_data.get("context") else {}
        with self._connect() as db:
            db.execute("""
                INSERT INTO omniogen_impact_previews
                (preview_id,tenant_id,mission_id,plan_hash,plan_json,decision,approval_status,created_at,expires_at,requested_by)
                VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (
                preview_id, tenant_id, plan.mission_id, self.plan_hash(plan),
                json.dumps(plan_data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str),
                result["decision"], approval_status, now.isoformat(), expires_at.isoformat(), actor_id,
            ))
        return {"preview_id": preview_id, "plan_hash": self.plan_hash(plan), "approval_status": approval_status, "expires_at": expires_at.isoformat(), "requested_by": actor_id}

    def decide(self, preview_id: str, decision: str, *, tenant_id: str | None, actor_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM omniogen_impact_previews WHERE preview_id=? AND tenant_id IS ?",
                (preview_id, tenant_id),
            ).fetchone()
            if row is None:
                return None
            if row["approval_status"] != "pending":
                raise ValueError("Impact Preview is not awaiting approval")
            if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
                db.execute("UPDATE omniogen_impact_previews SET approval_status='expired' WHERE preview_id=?", (preview_id,))
                db.commit()
                raise ValueError("Impact Preview approval has expired")
            updated_count = db.execute(
                """UPDATE omniogen_impact_previews
                   SET approval_status=?,decided_by=?
                   WHERE preview_id=? AND tenant_id IS ? AND approval_status='pending'""",
                (decision, actor_id, preview_id, tenant_id),
            ).rowcount
            if updated_count != 1:
                raise ValueError("Impact Preview decision was already processed")
            updated = db.execute(
                "SELECT * FROM omniogen_impact_previews WHERE preview_id=? AND tenant_id IS ?",
                (preview_id, tenant_id),
            ).fetchone()
            if updated is None:
                raise ValueError("Impact Preview disappeared during decision")
            return dict(updated)

    @staticmethod
    def _public_record(row: sqlite3.Row) -> dict[str, Any]:
        """Expose preview metadata without returning the stored plan/context payload."""
        return {
            "preview_id": row["preview_id"],
            "tenant_id": row["tenant_id"],
            "mission_id": row["mission_id"],
            "plan_hash": row["plan_hash"],
            "decision": row["decision"],
            "approval_status": row["approval_status"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "requested_by": row["requested_by"],
            "decided_by": row["decided_by"],
        }

    def list_previews(self, *, tenant_id: str | None, limit: int = 50) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(int(limit), 200))
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM omniogen_impact_previews
                   WHERE tenant_id IS ?
                   ORDER BY created_at DESC, rowid DESC LIMIT ?""",
                (tenant_id, bounded_limit),
            ).fetchall()
        return [self._public_record(row) for row in rows]

    def get_preview(self, preview_id: str, *, tenant_id: str | None) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM omniogen_impact_previews WHERE preview_id=? AND tenant_id IS ?",
                (preview_id, tenant_id),
            ).fetchone()
        return self._public_record(row) if row is not None else None

    def check_approval(self, preview_id: str | None, plan: ImpactPlan, *, tenant_id: str | None) -> bool:
        """Check a fresh approval without consuming it; execution consumes it atomically."""
        if not preview_id:
            return False
        with self._connect() as db:
            row = db.execute(
                "SELECT approval_status, mission_id, plan_hash, expires_at "
                "FROM omniogen_impact_previews WHERE preview_id=? AND tenant_id IS ?",
                (preview_id, tenant_id),
            ).fetchone()
        if row is None:
            return False
        try:
            expires_at = datetime.fromisoformat(row["expires_at"])
        except (TypeError, ValueError):
            return False
        return (
            row["approval_status"] == "approved"
            and row["mission_id"] == plan.mission_id
            and row["plan_hash"] == self.plan_hash(plan)
            and expires_at > datetime.now(timezone.utc)
        )

    def consume_approval(self, preview_id: str | None, plan: ImpactPlan, *, tenant_id: str | None) -> bool:
        if not preview_id:
            return False
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM omniogen_impact_previews WHERE preview_id=? AND tenant_id IS ?",
                (preview_id, tenant_id),
            ).fetchone()
            if row is None:
                return False
            expires_at = datetime.fromisoformat(row["expires_at"])
            if row["approval_status"] == "approved" and expires_at <= datetime.now(timezone.utc):
                db.execute(
                    "UPDATE omniogen_impact_previews SET approval_status='expired' WHERE preview_id=? AND approval_status='approved'",
                    (preview_id,),
                )
                return False
            valid = (
                row["approval_status"] == "approved"
                and row["mission_id"] == plan.mission_id
                and row["plan_hash"] == self.plan_hash(plan)
                and expires_at > datetime.now(timezone.utc)
            )
            if not valid:
                return False
            updated = db.execute(
                "UPDATE omniogen_impact_previews SET approval_status='consumed' WHERE preview_id=? AND approval_status='approved'",
                (preview_id,),
            )
            return updated.rowcount == 1
