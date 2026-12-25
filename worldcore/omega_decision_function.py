"""Second OMEGA main function: deterministic decision and approval center.

Analytical and audit capabilities are native and deterministic. Approval-state
transitions remain fail-closed until a separately authenticated approval store
is available; no recommendation authorizes execution.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import sqlite3
from math import isfinite
from pathlib import Path
from threading import RLock
from typing import Any
from uuid import uuid4

OMEGA_DECISION_CENTER_ID = "omega.decision_center"
OMEGA_DECISION_CENTER_NAME = "OMEGA – Decision & Approval Center"

_NAMES = [
"Prijem rozhodovaciho pozadavku", "Normalizace rozhodovaciho zadani",
"Kontrola uplnosti zadani", "Identifikace predmetu rozhodnuti",
"Stanoveni rozhodovaciho rozsahu", "Rozpoznani typu rozhodnuti",
"Kontrola pravomoci rozhodovat", "Kontrola povinneho schvaleni",
"Vytvoreni rozhodovaciho pripadu", "Evidence rozhodovaciho pozadavku",
"Shromazdeni dostupnych variant", "Validace variant",
"Kontrola jedinecnosti variant", "Kontrola popisu variant",
"Kontrola proveditelnosti variant", "Shromazdeni dukazu",
"Evidence zdroju dukazu", "Kontrola uplnosti dukazu",
"Kontrola duveryhodnosti zdroju", "Rozpoznani chybejicich dukazu",
"Vyhodnoceni kvality dukazu", "Rozpoznani protichudnych dukazu",
"Evidence nejistoty", "Vyhodnoceni jistoty",
"Kontrola aktualnosti informaci", "Stanoveni hodnoticich kriterii",
"Validace hodnoticich kriterii", "Prirazeni vah kriteriim",
"Kontrola konzistence vah", "Vypocet dopadu variant",
"Vyhodnoceni prinosu", "Vyhodnoceni nakladu",
"Vyhodnoceni casove narocnosti", "Vyhodnoceni vratnosti rozhodnuti",
"Vyhodnoceni provozniho rizika", "Vyhodnoceni financniho rizika",
"Vyhodnoceni pravniho rizika", "Vyhodnoceni bezpecnostniho rizika",
"Vyhodnoceni reputacniho rizika", "Souhrnne vyhodnoceni rizik",
"Kontrola rozpoctu", "Kontrola limitu", "Kontrola zavazku",
"Kontrola zavislosti", "Kontrola konfliktu zajmu",
"Kontrola pravidel a politik", "Kontrola souladu pozadavku",
"Kontrola zakazanych cinnosti", "Vyhodnoceni dopadu na uzivatele",
"Vyhodnoceni dopadu na system", "Vypocet bodoveho hodnoceni",
"Rozklad bodoveho hodnoceni", "Serazeni rozhodovacich variant",
"Rozpoznani shody vysledku", "Rozpoznani nerozhodneho vysledku",
"Rozpoznani dominantni varianty", "Kontrola citlivosti hodnoceni",
"Porovnani scenaru", "Vyhodnoceni alternativnich scenaru",
"Identifikace nejistych predpokladu", "Vytvoreni doporuceni",
"Zdokumentovani duvodu doporuceni", "Vytvoreni seznamu vyhrad",
"Stanoveni podminek schvaleni", "Rozhodnuti o nutnosti lidske kontroly",
"Predani ke schvaleni", "Evidence schvalovatele",
"Kontrola identity schvalovatele", "Kontrola rozsahu schvaleni",
"Zaznam schvaleni", "Zaznam zamitnuti",
"Zaznam pozadavku na doplneni", "Pozastaveni rozhodovaciho pripadu",
"Obnoveni rozhodovaciho pripadu", "Uzavreni rozhodovaciho pripadu",
"Kontrola platnosti schvaleni", "Kontrola expirace rozhodnuti",
"Revize rozhodnuti", "Opakovane vyhodnoceni variant",
"Porovnani noveho a puvodniho hodnoceni", "Evidence zmen rozhodnuti",
"Evidence odpovednosti", "Vytvoreni auditni stopy",
"Kontrola integrity zaznamu", "Vyhledani souvisejicich rozhodnuti",
"Kontrola historickych rozhodnuti", "Rozpoznani opakovanych vzorcu",
"Vyhodnoceni konzistence rozhodovani", "Kontrola rozhodovacich limitu",
"Kontrola delegovanych pravomoci", "Predani rozhodnuti nadrizenemu rizeni",
"Priprava bezpecneho vystupu", "Export rozhodovaciho protokolu",
"Souhrn rozhodovaciho pripadu", "Kontrola uplnosti rozhodovaciho protokolu",
"Zaverecna kontrola rozhodnuti", "Monitorovani naslednych podminek",
"Zpetna vazba k vysledku rozhodnuti", "Kontrola uzavreni a navazujicich opatreni",
"Centralni sebekontrola rozhodovaciho centra"
]

def _catalog() -> tuple[dict[str, Any], ...]:
    return tuple({
        "function_id": f"{OMEGA_DECISION_CENTER_ID}.{i:03d}",
        "parent_function_id": OMEGA_DECISION_CENTER_ID,
        "name": name, "kind": "subfunction", "sequence": i, "status": "registered",
    } for i, name in enumerate(_NAMES, 1))


class OmegaDecisionFunctionRegistry:
    parent = {
        "function_id": OMEGA_DECISION_CENTER_ID,
        "name": OMEGA_DECISION_CENTER_NAME,
        "kind": "main_function", "status": "registered",
        "depends_on": ["pico.omega.central_brain"],
    }

    def __init__(self) -> None:
        self._items = _catalog()
        self.validate()

    def list_subfunctions(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._items]

    def get_subfunction(self, function_id: str) -> dict[str, Any] | None:
        return next((dict(item) for item in self._items if item["function_id"] == function_id), None)

    def validate(self) -> dict[str, Any]:
        ids = [item["function_id"] for item in self._items]
        sequences = [item["sequence"] for item in self._items]
        if len(self._items) != 100 or len(ids) != len(set(ids)) or sequences != list(range(1, 101)):
            raise ValueError("OMEGA Decision Center must contain exactly 100 unique ordered subfunctions")
        if any(item["parent_function_id"] != self.parent["function_id"] for item in self._items):
            raise ValueError("Decision Center subfunction parent linkage is invalid")
        return {"parent_function_id": self.parent["function_id"], "subfunction_count": 100,
                "linked_count": 100, "depends_on": ["pico.omega.central_brain"], "valid": True}


class OmegaApprovalStore:
    """Durable approval-case ledger; identity proof remains external."""
    _STATES = {"pending", "approved", "rejected", "changes_requested", "paused", "closed", "expired"}

    def __init__(self, database_path: str) -> None:
        self._lock = RLock()
        self._anchor = None
        if database_path == ":memory:":
            self._database = f"file:omega_approvals_{uuid4().hex}?mode=memory&cache=shared"
            self._anchor = sqlite3.connect(self._database, uri=True, timeout=10)
            self._uri = True
        else:
            Path(database_path).expanduser().parent.mkdir(parents=True, exist_ok=True)
            self._database, self._uri = database_path, False
        with self._connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS omega_approval_cases (case_id TEXT PRIMARY KEY, subject TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL, approver_id TEXT, approval_scope TEXT, expires_at TEXT, history TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_omega_approval_state ON omega_approval_cases(state, updated_at)")

    def _connect(self):
        db = sqlite3.connect(self._database, uri=self._uri, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        item["history"] = json.loads(item["history"])
        return item

    def create(self, subject, payload, expires_at=None):
        if not isinstance(subject, str) or not subject.strip() or len(subject) > 300:
            raise ValueError("approval subject must contain 1 to 300 characters")
        if not isinstance(payload, dict):
            raise ValueError("approval payload must be an object")
        try:
            encoded_payload = json.dumps(payload, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("approval payload must contain finite JSON values") from exc
        if expires_at is not None:
            if not isinstance(expires_at, str):
                raise ValueError("expires_at must be an ISO-8601 timestamp")
            try:
                expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("expires_at must be an ISO-8601 timestamp") from exc
            if expiry.tzinfo is None:
                raise ValueError("expires_at must include a timezone")
        now, case_id = self._now(), str(uuid4())
        history = [{"action": "created", "actor": "omega", "at": now}]
        with self._lock, self._connect() as db:
            db.execute("INSERT INTO omega_approval_cases VALUES (?,?,?,?,?,?,?,?,?,?)",
                (case_id, subject.strip(), encoded_payload,
                 "pending", None, None, expires_at, json.dumps(history), now, now))
        return self.get(case_id)

    def get(self, case_id):
        with self._connect() as db:
            row = db.execute("SELECT * FROM omega_approval_cases WHERE case_id=?", (case_id,)).fetchone()
        return self._decode(row)

    def list(self, state=None, limit=100):
        if state is not None and state not in self._STATES:
            raise ValueError("unsupported approval state")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        with self._connect() as db:
            rows = db.execute("SELECT * FROM omega_approval_cases WHERE (? IS NULL OR state=?) ORDER BY updated_at DESC LIMIT ?", (state, state, limit)).fetchall()
        return [self._decode(row) for row in rows]

    def record_approver(self, case_id, approver_id, scopes):
        if (not isinstance(approver_id, str) or not approver_id.strip()
                or not isinstance(scopes, list) or not scopes
                or any(not isinstance(scope, str) or not scope.strip() for scope in scopes)):
            raise ValueError("verified approver identity and string scopes are required")
        now = self._now()
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM omega_approval_cases WHERE case_id=?", (case_id,)).fetchone()
            if row is None:
                raise KeyError("Approval case not found")
            if row["state"] != "pending":
                raise ValueError("Approver can only be registered on a pending case")
            if row["expires_at"] and datetime.fromisoformat(
                row["expires_at"].replace("Z", "+00:00")
            ) <= datetime.now(timezone.utc):
                raise ValueError("Approval case has expired")
            history = json.loads(row["history"])
            history.append({"action": "approver_registered", "actor": approver_id.strip(),
                "at": now, "scopes": sorted(set(scopes))})
            db.execute("UPDATE omega_approval_cases SET approver_id=?, history=?, updated_at=? WHERE case_id=?",
                (approver_id.strip(), json.dumps(history, sort_keys=True), now, case_id))
            updated = db.execute("SELECT * FROM omega_approval_cases WHERE case_id=?", (case_id,)).fetchone()
        return self._decode(updated)
    def transition(self, case_id, action, actor, target, scope=None, note=""):
        if target not in self._STATES or not isinstance(actor, str) or not actor.strip():
            raise ValueError("valid target state and authenticated actor are required")
        if not isinstance(note, str):
            raise ValueError("approval note must be text")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError("case_id must be non-empty text")
        now = self._now()
        allowed = {"approved": {"pending"}, "rejected": {"pending"},
            "changes_requested": {"pending"}, "paused": {"pending", "changes_requested"},
            "pending": {"paused", "changes_requested"},
            "closed": {"approved", "rejected", "changes_requested", "paused", "expired"},
            "expired": {"pending", "paused", "changes_requested"}}
        with self._lock, self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM omega_approval_cases WHERE case_id=?", (case_id,)).fetchone()
            if row is None:
                raise KeyError("Approval case not found")
            if row["state"] not in allowed.get(target, set()):
                raise ValueError(f"Invalid approval transition: {row['state']} -> {target}")
            if target != "expired" and row["expires_at"] and datetime.fromisoformat(
                row["expires_at"].replace("Z", "+00:00")
            ) <= datetime.now(timezone.utc):
                raise ValueError("Approval case has expired")
            history = json.loads(row["history"])
            history.append({"action": action, "actor": actor.strip(), "at": now,
                "target_state": target, "scope": scope, "note": note[:1000]})
            db.execute("UPDATE omega_approval_cases SET state=?, approver_id=COALESCE(?,approver_id), approval_scope=COALESCE(?,approval_scope), history=?, updated_at=? WHERE case_id=?",
                (target, actor.strip(), scope, json.dumps(history, sort_keys=True), now, case_id))
            updated = db.execute("SELECT * FROM omega_approval_cases WHERE case_id=?", (case_id,)).fetchone()
        return self._decode(updated)

class OmegaDecisionFunctionRuntime:
    """Executes native analysis; approval mutations are deliberately gated."""

    APPROVAL_GATED = set(range(66, 79))

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.decision_function_registry
        self.approvals = OmegaApprovalStore(omega.context.database_path)
        self._handlers = {
            sequence: (self._evaluate if sequence == 1 else
                       self._self_check if sequence == 100 else
                       self._approval_workflow if sequence in self.APPROVAL_GATED else
                       lambda data, seq=sequence: self._analyze(seq, data))
            for sequence in range(1, 101)
        }

    def validate_coverage(self) -> dict[str, Any]:
        """Validate all 100 dispatch routes without claiming 100 separate algorithms."""
        registry = self.registry.validate()
        expected = set(range(1, 101))
        actual = set(self._handlers)
        if actual != expected:
            raise ValueError(
                "OMEGA Decision Center dispatch coverage mismatch: "
                f"missing={sorted(expected - actual)}, unknown={sorted(actual - expected)}"
            )
        if self.APPROVAL_GATED != set(range(66, 79)):
            raise ValueError("OMEGA Decision Center approval gate coverage is invalid")
        return {
            "valid": registry["valid"] is True and actual == expected,
            "total": 100,
            "dispatch_ready": len(actual),
            "dispatch_unmapped": len(expected - actual),
            "shared_analysis_routes": 85,
            "approval_workflow_routes": len(self.APPROVAL_GATED),
            "identity_provider_required_routes": 9,
        }

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        coverage = self.validate_coverage()
        implemented = coverage["dispatch_ready"]
        return {
            "parent_function_id": OMEGA_DECISION_CENTER_ID, "total": 100,
            "implemented": implemented, "dispatch_ready": implemented,
            "dispatch_unmapped": coverage["dispatch_unmapped"],
            "adapter_required": coverage["dispatch_unmapped"],
            "shared_analysis_routes": coverage["shared_analysis_routes"],
            "approval_gated": coverage["approval_workflow_routes"],
            "external_identity_provider_required": coverage["identity_provider_required_routes"],
            "execution_authorized": False,
            "coverage_valid": coverage["valid"],
            "capabilities": [{
                **item,
                "execution_status": (
                    "identity_provider_required" if item["sequence"] in {67, 68, 69, 70, 71, 72, 73, 74, 75}
                    else "approval_workflow" if item["sequence"] in self.APPROVAL_GATED
                    else "shared_analysis" if item["sequence"] not in {1, 100}
                    else "native_engine" if item["sequence"] == 1
                    else "self_check"
                ),
            } for item in items],
        }

    def execute(self, function_id: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        if not isinstance(function_id, str):
            raise TypeError("function_id must be text")
        data = {} if payload is None else payload
        if not isinstance(data, dict) or len(data) > 64:
            raise ValueError("payload must be an object with at most 64 fields")
        item = self.registry.get_subfunction(function_id)
        if item is None:
            raise KeyError("Unknown OMEGA Decision Center subfunction")
        sequence = item["sequence"]
        handler = self._handlers.get(sequence)
        if handler is None:
            return {"function_id": function_id, "parent_function_id": OMEGA_DECISION_CENTER_ID,
                    "status": "adapter_required", "executed": False}
        if sequence in self.APPROVAL_GATED:
            data = {**data, "_omega_sequence": sequence}
        result = handler(data)
        blocked = isinstance(result, dict) and result.get("status") == "identity_provider_required"
        return {"function_id": function_id, "parent_function_id": OMEGA_DECISION_CENTER_ID,
                "name": item["name"], "status": "identity_provider_required" if blocked else "completed",
                "executed": not blocked, "execution_authorized": False, "result": result}

    def _evaluate(self, data: dict[str, Any]) -> dict[str, Any]:
        subject, options = data.get("subject"), data.get("options")
        if not isinstance(subject, str) or not isinstance(options, list):
            raise ValueError("payload.subject and payload.options are required")
        return self.omega.evaluate_decision(
            subject, options, budget=data.get("budget"), actor=data.get("actor", "omega")
        )

    def _analyze(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        subject = data.get("subject", "")
        if not isinstance(subject, str) or len(subject) > 300:
            raise ValueError("subject must be text up to 300 characters")
        subject = " ".join(subject.split())
        options = data.get("options", [])
        if not isinstance(options, list) or len(options) > 10:
            raise ValueError("options must be a list of at most 10 objects")
        if any(not isinstance(option, dict) for option in options):
            raise ValueError("each option must be an object")
        evidence = data.get("evidence", [])
        if not isinstance(evidence, list) or len(evidence) > 300:
            raise ValueError("evidence must be a list of at most 300 items")
        variants = [dict(option) for option in options]
        ids = [item.get("option_id") for item in variants]
        valid_ids = all(isinstance(value, str) and value.strip() for value in ids)
        unique_ids = valid_ids and len(ids) == len(set(ids))
        missing = [key for key in ("subject", "options") if not data.get(key)]
        risks = []
        costs = []
        for option in variants:
            risk = option.get("risk")
            cost = option.get("cost", 0)
            if risk is not None:
                if isinstance(risk, bool) or not isinstance(risk, (int, float)) or not isfinite(risk) or risk < 0:
                    raise ValueError("option risk must be a finite non-negative number")
                risks.append(risk)
            if isinstance(cost, bool) or not isinstance(cost, (int, float)) or not isfinite(cost) or cost < 0:
                raise ValueError("option cost must be a finite non-negative number")
            costs.append(cost)
        evidence_refs = []
        for option in variants:
            option_refs = option.get("evidence_refs", [])
            if not isinstance(option_refs, list) or len(option_refs) > 30 or any(
                not isinstance(ref, str) or not ref.strip() or len(ref) > 300
                for ref in option_refs
            ):
                raise ValueError("each option evidence_refs must be a list of up to 30 references")
            evidence_refs.extend(option_refs)
        refs = evidence_refs
        score = None
        ranked = []
        if sequence in {51, 52, 53, 54, 55, 56, 61, 62, 79, 80} and len(variants) >= 2:
            score_result = self.omega.decision_engine.evaluate(
                subject or "Decision review", variants, budget=data.get("budget"),
                actor=data.get("actor", "omega"),
            )
            ranked = score_result["ranked_options"]
            score = score_result
        if sequence == 2:
            return {"subject": " ".join(subject.split()), "normalized": True}
        if sequence == 3:
            return {"complete": not missing and len(variants) >= 2,
                    "missing_fields": missing, "option_count": len(variants)}
        if sequence in {4, 5, 6}:
            return {"subject": subject.strip(), "scope": data.get("scope", "unspecified"),
                    "decision_type": data.get("decision_type", "unspecified")}
        if sequence in {7, 8, 65, 89, 90, 91}:
            required = sequence in {8, 65, 89, 90, 91} or bool(data.get("high_impact"))
            return {"authority_verified": False, "human_review_required": required,
                    "approval_required": required, "execution_authorized": False,
                    "status": "requires_authority_check"}
        if sequence in {9, 10, 81, 82, 83, 84, 92, 93, 94, 95, 96, 97, 98}:
            return {"case_reference": data.get("case_id"), "subject": subject,
                    "recorded": False, "audit_source": "kernel_audit_log",
                    "audit_integrity": self.omega.audit_integrity(),
                    "case_payload_received": bool(data), "execution_authorized": False}
        if sequence in {11, 12, 13, 14, 15}:
            return {"option_count": len(variants), "unique_ids": unique_ids,
                    "valid_ids": valid_ids, "descriptions_complete": all(
                        isinstance(item.get("title"), str) and bool(item["title"].strip())
                        for item in variants),
                    "feasible_flags": [item.get("feasible") for item in variants]}
        if sequence in range(16, 26):
            return {"evidence_count": len(evidence), "references": refs,
                    "missing_evidence": not bool(evidence or refs),
                    "confidence_values": [item.get("confidence") for item in variants],
                    "contradiction_flags": data.get("contradictions", []),
                    "uncertainty": data.get("uncertainty", None),
                    "freshness": data.get("evidence_dates", [])}
        if sequence in range(26, 30):
            criteria = data.get("criteria", [])
            if not isinstance(criteria, list) or len(criteria) > 30:
                raise ValueError("criteria must be a list of at most 30 items")
            if any(not isinstance(item, dict) for item in criteria):
                raise ValueError("each criterion must be an object")
            weights = [item.get("weight") for item in criteria]
            valid_weights = all(isinstance(w, (int, float)) and not isinstance(w, bool)
                                and isfinite(w) and w >= 0 for w in weights)
            return {"criteria": criteria, "weights_valid": valid_weights,
                    "weight_total": round(sum(weights), 6) if valid_weights else None}
        if sequence in range(30, 41) or sequence in {49, 50, 57, 58, 59, 60}:
            return {"option_impacts": [{"option_id": item.get("option_id"),
                    "impact": item.get("impact"), "cost": item.get("cost"),
                    "risk": item.get("risk"), "reversibility": item.get("reversibility"),
                    "duration": item.get("duration"), "external_effect": item.get("external_effect")}
                    for item in variants],
                    "risk_values": risks, "cost_values": costs,
                    "risk_summary": {"max": max(risks) if risks else None,
                                     "high_risk_count": sum(value >= 4 for value in risks)}}
        if sequence in range(41, 49):
            budget = data.get("budget")
            if budget is not None and (isinstance(budget, bool) or
                    not isinstance(budget, (int, float)) or not isfinite(budget) or budget < 0):
                raise ValueError("budget must be a finite non-negative number")
            return {"budget": budget, "costs": costs,
                    "within_budget": [cost <= budget for cost in costs] if budget is not None else None,
                    "constraints": data.get("constraints", []),
                    "conflicts_of_interest": data.get("conflicts_of_interest", []),
                    "policy_flags": data.get("policy_flags", [])}
        if sequence in {51, 52, 53, 54, 55, 56, 61, 62, 79, 80}:
            return {"evaluation": score, "ranked_options": ranked,
                    "recommended_option_id": score.get("recommended_option_id") if score else None,
                    "human_decision_required": True, "execution_authorized": False}
        if sequence in {63, 64}:
            return {"reservations": data.get("reservations", []),
                    "approval_conditions": data.get("approval_conditions", []),
                    "human_approval_required": True, "execution_authorized": False}
        if sequence in {85, 86, 87, 88}:
            decisions = self.omega.list_decisions(limit=100)
            return {"historical_decision_count": len(decisions),
                    "decisions": decisions, "comparison_subject": subject}
        if sequence == 99:
            return {"registry": self.registry.validate(),
                    "capabilities": self.list_capabilities()["implemented"],
                    "audit_integrity": self.omega.audit_integrity(),
                    "execution_authorized": False}
        return {"input_valid": True, "sequence": sequence, "subject": subject,
                "option_count": len(variants), "evidence_count": len(evidence),
                "missing_fields": missing, "execution_authorized": False}

    def _approval_workflow(self, data: dict[str, Any]) -> dict[str, Any]:
        sequence = data.get("_omega_sequence")
        if isinstance(sequence, bool) or not isinstance(sequence, int):
            raise ValueError("approval action sequence is missing")
        case_id = data.get("case_id")
        if sequence == 66:
            case = self.approvals.create(data.get("subject", ""),
                {key: value for key, value in data.items() if key != "_omega_sequence"},
                data.get("expires_at"))
            self._audit_approval("created", case, "omega")
            return {"status": "created", "case": case, "execution_authorized": False}
        if sequence in {76, 77}:
            case = self.approvals.get(case_id)
            if case is None:
                raise KeyError("Approval case not found")
            expiry = case.get("expires_at")
            expired = bool(expiry and datetime.fromisoformat(expiry.replace("Z", "+00:00")) <= datetime.now(timezone.utc))
            if sequence == 77 and expired and case["state"] == "pending":
                case = self.approvals.transition(case_id, "expired", "omega", "expired")
                self._audit_approval("expired", case, "omega")
            return {"case": case, "valid": not expired and case["state"] == "pending",
                    "expired": expired, "execution_authorized": False}
        if sequence == 78:
            case = self.approvals.get(case_id)
            if case is None:
                raise KeyError("Approval case not found")
            return {"case": case, "history": case["history"], "execution_authorized": False}
        provider = self.omega._services.get("approval_identity_provider")
        verify = getattr(provider, "verify_approval", None) if provider is not None else None
        if not callable(verify):
            return {"status": "identity_provider_required", "executed": False,
                    "required_service": "approval_identity_provider.verify_approval",
                    "case_id": case_id, "execution_authorized": False}
        assertion = verify({key: value for key, value in data.items() if key != "_omega_sequence"})
        if not isinstance(assertion, dict) or assertion.get("verified") is not True:
            raise PermissionError("Approval identity assertion was not verified")
        actor, scopes = assertion.get("approver_id"), assertion.get("scopes", [])
        if (not isinstance(actor, str) or not actor.strip() or not isinstance(scopes, list)
                or any(not isinstance(scope, str) or not scope.strip() for scope in scopes)):
            raise PermissionError("Verified assertion is missing approver identity or valid scopes")
        if sequence == 67:
            case = self.approvals.get(case_id)
            if case is None:
                raise KeyError("Approval case not found")
            if "omega:approval:register" not in scopes:
                raise PermissionError("Approver lacks registration scope")
            case = self.approvals.record_approver(case_id, actor, scopes)
            self._audit_approval("approver_registered", case, actor)
            return {"case_id": case_id, "approver_id": actor, "identity_verified": True,
                    "registered": True, "case": case, "execution_authorized": False}
        if sequence == 68:
            if self.approvals.get(case_id) is None:
                raise KeyError("Approval case not found")
            return {"approver_id": actor, "identity_verified": True,
                    "provider": type(provider).__name__, "execution_authorized": False}
        if sequence == 69:
            if self.approvals.get(case_id) is None:
                raise KeyError("Approval case not found")
            scope = data.get("approval_scope")
            if not isinstance(scope, str) or not scope.strip() or scope not in scopes:
                raise PermissionError("Approver is not authorized for the requested scope")
            return {"approver_id": actor, "scope_verified": True,
                    "approval_scope": scope, "execution_authorized": False}
        transitions = {70: ("approved", "approve"), 71: ("rejected", "reject"),
            72: ("changes_requested", "request_changes"), 73: ("paused", "pause"),
            74: ("pending", "resume"), 75: ("closed", "close")}
        if sequence not in transitions:
            raise ValueError("Unsupported approval workflow action")
        target, action = transitions[sequence]
        scope = f"omega:approval:{action}"
        if scope not in scopes:
            raise PermissionError(f"Approver lacks required scope: {scope}")
        case = self.approvals.transition(case_id, action, actor, target,
            data.get("approval_scope"), data.get("note", ""))
        self._audit_approval(action, case, actor)
        return {"status": target, "case": case, "approver_id": actor,
                "identity_verified": True, "execution_authorized": False}

    def _audit_approval(self, action: str, case: dict[str, Any], actor: str) -> None:
        self.omega.kernel.record_event(f"omega.approval.{action}",
            {"case_id": case["case_id"], "state": case["state"],
             "subject": case["subject"]}, actor_id=actor)
    def _self_check(self, data: dict[str, Any]) -> dict[str, Any]:
        links = self.registry.validate()
        coverage = self.list_capabilities()
        return {"valid": links["valid"] and coverage["total"] == 100,
                "links": links, "implemented_count": coverage["implemented"],
                "approval_gated_count": coverage["approval_gated"],
                "adapter_required_count": coverage["adapter_required"],
                "execution_authorized": False}
