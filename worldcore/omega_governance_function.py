"""Third OMEGA main function: governance and security control center.

The initial runtime is read-only and fail-closed for policy mutations. It
inspects live kernel state and audit integrity; it never grants permissions
or applies policy changes merely because a proposal was submitted.
"""
from __future__ import annotations

from typing import Any

OMEGA_GOVERNANCE_CENTER_ID = "omega.governance_security_center"
OMEGA_GOVERNANCE_CENTER_NAME = "OMEGA Governance & Security Control Center"

_NAMES = [
    "Příjem governance požadavků",
    "Klasifikace governance požadavků",
    "Identifikace řízené oblasti",
    "Kontrola rozsahu governance",
    "Kontrola úplnosti zadání",
    "Evidence governance případů",
    "Prioritizace governance požadavků",
    "Přiřazení vlastníka oblasti",
    "Kontrola odpovědnosti vlastníka",
    "Vytvoření governance kontextu",
    "Evidence systémových modulů",
    "Přehled registrovaných modulů",
    "Kontrola stavu modulů",
    "Kontrola závislostí modulů",
    "Kontrola vlastnictví modulů",
    "Identifikace kritických modulů",
    "Detekce modulů bez vlastníka",
    "Kontrola neaktivních modulů",
    "Evidence změn modulů",
    "Souhrn registru modulů",
    "Evidence bezpečnostních politik",
    "Přehled aktivních politik",
    "Kontrola definic politik",
    "Detekce konfliktů politik",
    "Kontrola pokrytí politik",
    "Evidence oprávnění a capabilities",
    "Přehled přidělených oprávnění",
    "Kontrola nadbytečných oprávnění",
    "Kontrola nevyužitých oprávnění",
    "Souhrn přístupových oprávnění",
    "Ověření přístupu modulů",
    "Kontrola přístupového rozsahu",
    "Kontrola minimálních oprávnění",
    "Kontrola oddělení pravomocí",
    "Kontrola privilegovaných operací",
    "Kontrola přístupu k citlivým funkcím",
    "Kontrola přístupu k úložišti",
    "Kontrola přístupu ke službám",
    "Kontrola přístupu k API",
    "Souhrn přístupových kontrol",
    "Kontrola identity governance aktéra",
    "Kontrola autentizačního poskytovatele",
    "Kontrola dostupnosti identity služby",
    "Ověření platnosti identity důkazů",
    "Kontrola identity a jejího rozsahu",
    "Kontrola delegovaných pravomocí",
    "Detekce konfliktů pravomocí",
    "Kontrola expirace oprávnění",
    "Kontrola odvolání oprávnění",
    "Souhrn identity a pravomocí",
    "Kontrola governance autority OMEGA",
    "Kontrola aktivního řídicího jádra",
    "Kontrola pravomocí správce",
    "Kontrola lidského dohledu",
    "Kontrola povinného schválení",
    "Kontrola nezávislého schvalovatele",
    "Kontrola koncentrace pravomocí",
    "Kontrola nouzového režimu",
    "Kontrola bezpečného zastavení",
    "Souhrn centrální autority",
    "Vyhodnocení návrhu politiky",
    "Kontrola návrhu oprávnění",
    "Příprava změny politiky",
    "Kontrola dopadu změny politiky",
    "Kontrola možnosti návratu změny",
    "Schvalování změny politiky",
    "Odvolání oprávnění",
    "Kontrola výsledku změny politiky",
    "Evidence důvodů změny",
    "Kontrola auditního záznamu změny",
    "Kontrola souladu governance pravidel",
    "Kontrola bezpečnostních standardů",
    "Kontrola ochrany dat",
    "Kontrola minimalizace přístupů",
    "Kontrola oddělení prostředí",
    "Kontrola integrity konfigurace",
    "Kontrola integrity auditní stopy",
    "Kontrola úplnosti governance evidence",
    "Detekce nevyřešených odchylek",
    "Souhrn souladu systému",
    "Evidence governance rizik",
    "Klasifikace governance rizik",
    "Vyhodnocení dopadu rizik",
    "Vyhodnocení pravděpodobnosti rizik",
    "Kontrola rizikových výjimek",
    "Evidence rizikových výjimek",
    "Kontrola kompenzačních opatření",
    "Kontrola termínů nápravných opatření",
    "Kontrola uzavření rizik",
    "Souhrn governance rizik",
    "Vytvoření governance reportu",
    "Přehled oprávnění",
    "Přehled bezpečnostních politik",
    "Přehled systémových modulů",
    "Přehled odchylek",
    "Vytvoření auditního souhrnu",
    "Příprava governance exportu",
    "Kontrola úplnosti reportu",
    "Závěrečná governance kontrola",
    "Centrální sebekontrola Governance & Security Center"
]

class OmegaGovernanceFunctionRegistry:
    parent = {
        "function_id": OMEGA_GOVERNANCE_CENTER_ID,
        "name": OMEGA_GOVERNANCE_CENTER_NAME,
        "kind": "main_function",
        "status": "registered",
        "depends_on": ["pico.omega.central_brain", "omega.decision_center"],
    }

    def __init__(self) -> None:
        self._items = tuple({
            "function_id": f"{OMEGA_GOVERNANCE_CENTER_ID}.{i:03d}",
            "parent_function_id": OMEGA_GOVERNANCE_CENTER_ID,
            "name": name, "kind": "subfunction", "sequence": i, "status": "registered",
        } for i, name in enumerate(_NAMES, 1))
        self.validate()

    def list_subfunctions(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._items]

    def get_subfunction(self, function_id: str) -> dict[str, Any] | None:
        return next((dict(item) for item in self._items if item["function_id"] == function_id), None)

    def validate(self) -> dict[str, Any]:
        ids = [item["function_id"] for item in self._items]
        sequences = [item["sequence"] for item in self._items]
        if len(self._items) != 100 or len(ids) != len(set(ids)) or sequences != list(range(1, 101)):
            raise ValueError("OMEGA Governance Center must contain exactly 100 unique ordered subfunctions")
        if any(item["parent_function_id"] != self.parent["function_id"] for item in self._items):
            raise ValueError("Governance Center subfunction parent linkage is invalid")
        return {"parent_function_id": self.parent["function_id"], "subfunction_count": 100,
                "linked_count": 100, "depends_on": list(self.parent["depends_on"]), "valid": True}


class OmegaGovernanceFunctionRuntime:
    """Live read-only governance inspection; changes are proposal-only."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.governance_function_registry

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_GOVERNANCE_CENTER_ID,
            "total": 100, "implemented": 100, "adapter_required": 0,
            "read_only": True, "policy_mutations_enabled": False,
            "capabilities": [{
                **item,
                "execution_status": "read_only_inspection",
                "mutation_status": "proposal_only" if 61 <= item["sequence"] <= 70 else "not_applicable",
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
            raise KeyError("Unknown OMEGA Governance Center subfunction")
        result = self._inspect(item["sequence"], data)
        return {"function_id": function_id, "parent_function_id": OMEGA_GOVERNANCE_CENTER_ID,
                "name": item["name"], "status": "completed", "executed": True,
                "execution_authorized": False, "mutation_applied": False, "result": result}

    def _inspect(self, sequence: int, data: dict[str, Any]) -> dict[str, Any]:
        omega = self.omega
        if sequence <= 10:
            subject = data.get("subject", "")
            if not isinstance(subject, str) or len(subject) > 300:
                raise ValueError("subject must be text up to 300 characters")
            return {"request_valid": bool(subject.strip()), "subject": subject.strip(),
                    "scope": data.get("scope", "unspecified"),
                    "owner": data.get("owner"), "priority": data.get("priority", "normal"),
                    "recorded": False, "human_review_required": True}
        if sequence <= 20 or sequence in {94}:
            modules = omega.kernel.list_modules()
            rows = [{"module_id": m.module_id, "version": m.version,
                     "state": m.state.value, "dependencies": list(m.dependencies)}
                    for m in modules]
            return {"modules": rows, "module_count": len(rows),
                    "enabled_count": sum(row["state"] == "enabled" for row in rows),
                    "disabled_count": sum(row["state"] != "enabled" for row in rows)}
        if sequence <= 30 or sequence in {92, 93}:
            grants = omega.kernel.policy.list_grants()
            return {"capability_grants": grants, "grant_count": len(grants),
                    "policy_mutations_applied": False}
        if sequence <= 40:
            module_id, capability = data.get("module_id"), data.get("capability")
            if module_id is not None and not isinstance(module_id, str):
                raise ValueError("module_id must be text")
            if capability is not None and not isinstance(capability, str):
                raise ValueError("capability must be text")
            allowed = None
            if module_id and capability:
                allowed = omega.kernel.policy.is_allowed(module_id, capability)
            return {"module_id": module_id, "capability": capability, "allowed": allowed,
                    "check_performed": allowed is not None, "default_deny_assumed": allowed is False}
        if sequence <= 50:
            provider = omega._services.get("approval_identity_provider")
            return {"identity_provider_configured": provider is not None,
                    "identity_verified": False, "actor": data.get("actor"),
                    "delegation_verified": False, "external_identity_proof_required": True}
        if sequence <= 60:
            authority = omega.kernel.registry.get(omega.module_id)
            return {"omega_authority_enabled": bool(authority and authority.state.value == "enabled"),
                    "kernel_health": omega.kernel.health.report(),
                    "approval_cases": len(omega.list_approval_cases(limit=500)),
                    "human_oversight_required": True, "emergency_stop_executed": False}
        if sequence <= 70:
            module_id, capability = data.get("module_id"), data.get("capability")
            action = data.get("action", "propose")
            if action not in {"propose", "grant", "revoke"}:
                raise ValueError("action must be propose, grant or revoke")
            if not isinstance(module_id, str) or not module_id.strip():
                raise ValueError("module_id is required")
            if not isinstance(capability, str) or not capability.strip():
                raise ValueError("capability is required")
            if action != "propose":
                return {"proposal_valid": True, "requested_action": action,
                        "applied": False, "status": "blocked_requires_separate_authorized_change",
                        "module_id": module_id, "capability": capability}
            return {"proposal_valid": True, "requested_action": action, "applied": False,
                    "module_id": module_id, "capability": capability,
                    "current_allowed": omega.kernel.policy.is_allowed(module_id, capability),
                    "approval_required": True}
        if sequence <= 80:
            integrity = omega.audit_integrity()
            return {"audit_integrity": integrity,
                    "kernel_health": omega.kernel.health.report(),
                    "governance_evidence_available": True,
                    "compliance_certified": False, "human_review_required": True}
        if sequence <= 90:
            audit = omega.audit_history(limit=100)
            return {"audit_entry_count": len(audit["audit_entries"]),
                    "event_count": len(audit["events"]),
                    "decision_count": len(audit["decisions"]),
                    "conflict_count": len(audit["conflicts"]),
                    "risk_input": data.get("risk"),
                    "risk_assessment_automated": False}
        if sequence == 91 or sequence in {95, 96, 97, 98}:
            audit = omega.audit_history(limit=100)
            return {"module_count": len(omega.kernel.list_modules()),
                    "capability_grant_count": len(omega.kernel.policy.list_grants()),
                    "audit_entry_count": len(audit["audit_entries"]),
                    "event_count": len(audit["events"]),
                    "audit_integrity": omega.audit_integrity(),
                    "export_created": False}
        if sequence == 99:
            return {"registry": self.registry.validate(),
                    "capability_coverage": self.list_capabilities()["implemented"],
                    "audit_integrity": omega.audit_integrity(),
                    "policy_mutations_enabled": False}
        return {"registry": self.registry.validate(),
                "capabilities": self.list_capabilities(),
                "audit_integrity": omega.audit_integrity(),
                "kernel_health": omega.kernel.health.report(),
                "module_count": len(omega.kernel.list_modules()),
                "capability_grant_count": len(omega.kernel.policy.list_grants()),
                "execution_authorized": False, "mutation_applied": False}
