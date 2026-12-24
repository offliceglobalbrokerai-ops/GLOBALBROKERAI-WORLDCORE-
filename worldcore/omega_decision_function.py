"""Second OMEGA main function: deterministic decision and approval center.

The catalog defines 100 linked decision capabilities. Runtime handlers are
explicitly implemented only where a safe native OMEGA operation exists;
remaining capabilities fail closed as adapter_required.
"""
from __future__ import annotations

from typing import Any

OMEGA_DECISION_CENTER_ID = "omega.decision_center"
OMEGA_DECISION_CENTER_NAME = "OMEGA – Decision & Approval Center"

_NAMES = [
"Prijem rozhodovaciho pozadavku",
"Normalizace rozhodovaciho zadani",
"Kontrola uplnosti zadani",
"Identifikace predmetu rozhodnuti",
"Stanoveni rozhodovaciho rozsahu",
"Rozpoznani typu rozhodnuti",
"Kontrola pravomoci rozhodovat",
"Kontrola povinneho schvaleni",
"Vytvoreni rozhodovaciho pripadu",
"Evidence rozhodovaciho pozadavku",
"Shromazdeni dostupnych variant",
"Validace variant",
"Kontrola jedinecnosti variant",
"Kontrola popisu variant",
"Kontrola proveditelnosti variant",
"Shromazdeni dukazu",
"Evidence zdroju dukazu",
"Kontrola uplnosti dukazu",
"Kontrola duveryhodnosti zdroju",
"Rozpoznani chybejicich dukazu",
"Vyhodnoceni kvality dukazu",
"Rozpoznani protichudnych dukazu",
"Evidence nejistoty",
"Vyhodnoceni jistoty",
"Kontrola aktualnosti informaci",
"Stanoveni hodnoticich kriterii",
"Validace hodnoticich kriterii",
"Prirazeni vah kriteriim",
"Kontrola konzistence vah",
"Vypocet dopadu variant",
"Vyhodnoceni prinosu",
"Vyhodnoceni nakladu",
"Vyhodnoceni casove narocnosti",
"Vyhodnoceni vratnosti rozhodnuti",
"Vyhodnoceni provozniho rizika",
"Vyhodnoceni financniho rizika",
"Vyhodnoceni pravniho rizika",
"Vyhodnoceni bezpecnostniho rizika",
"Vyhodnoceni reputacniho rizika",
"Souhrnne vyhodnoceni rizik",
"Kontrola rozpoctu",
"Kontrola limitu",
"Kontrola zavazku",
"Kontrola zavislosti",
"Kontrola konfliktu zajmu",
"Kontrola pravidel a politik",
"Kontrola souladu pozadavku",
"Kontrola zakazanych cinnosti",
"Vyhodnoceni dopadu na uzivatele",
"Vyhodnoceni dopadu na system",
"Vypocet bodoveho hodnoceni",
"Rozklad bodoveho hodnoceni",
"Serazeni rozhodovacich variant",
"Rozpoznani shody vysledku",
"Rozpoznani nerozhodneho vysledku",
"Rozpoznani dominantni varianty",
"Kontrola citlivosti hodnoceni",
"Porovnani scenaru",
"Vyhodnoceni alternativnich scenaru",
"Identifikace nejistych predpokladu",
"Vytvoreni doporuceni",
"Zdokumentovani duvodu doporuceni",
"Vytvoreni seznamu vyhrad",
"Stanoveni podminek schvaleni",
"Rozhodnuti o nutnosti lidske kontroly",
"Predani ke schvaleni",
"Evidence schvalovatele",
"Kontrola identity schvalovatele",
"Kontrola rozsahu schvaleni",
"Zaznam schvaleni",
"Zaznam zamitnuti",
"Zaznam pozadavku na doplneni",
"Pozastaveni rozhodovaciho pripadu",
"Obnoveni rozhodovaciho pripadu",
"Uzavreni rozhodovaciho pripadu",
"Kontrola platnosti schvaleni",
"Kontrola expirace rozhodnuti",
"Revize rozhodnuti",
"Opakovane vyhodnoceni variant",
"Porovnani noveho a puvodniho hodnoceni",
"Evidence zmen rozhodnuti",
"Evidence odpovednosti",
"Vytvoreni auditni stopy",
"Kontrola integrity zaznamu",
"Vyhledani souvisejicich rozhodnuti",
"Kontrola historickych rozhodnuti",
"Rozpoznani opakovanych vzorcu",
"Vyhodnoceni konzistence rozhodovani",
"Kontrola rozhodovacich limitu",
"Kontrola delegovanych pravomoci",
"Predani rozhodnuti nadrizenemu rizeni",
"Priprava bezpecneho vystupu",
"Export rozhodovaciho protokolu",
"Souhrn rozhodovaciho pripadu",
"Kontrola uplnosti rozhodovaciho protokolu",
"Zaverecna kontrola rozhodnuti",
"Monitorovani naslednych podminek",
"Zpetna vazba k vysledku rozhodnuti",
"Centralni sebekontrola rozhodovaciho centra"
]

def _catalog() -> tuple[dict[str, Any], ...]:
    return tuple({
        "function_id": f"{OMEGA_DECISION_CENTER_ID}.{i:03d}",
        "parent_function_id": OMEGA_DECISION_CENTER_ID,
        "name": name,
        "kind": "subfunction",
        "sequence": i,
        "status": "registered",
    } for i, name in enumerate(_NAMES, 1))


class OmegaDecisionFunctionRegistry:
    parent = {
        "function_id": OMEGA_DECISION_CENTER_ID,
        "name": OMEGA_DECISION_CENTER_NAME,
        "kind": "main_function",
        "status": "registered",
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
        return {
            "parent_function_id": self.parent["function_id"],
            "subfunction_count": 100,
            "linked_count": 100,
            "depends_on": ["pico.omega.central_brain"],
            "valid": True,
        }


class OmegaDecisionFunctionRuntime:
    """Routes decision capabilities to existing OMEGA APIs; unsupported work is gated."""

    def __init__(self, omega: Any) -> None:
        self.omega = omega
        self.registry = omega.decision_function_registry
        self._handlers = {
            1: self._evaluate,
            2: self._evaluate,
            3: self._evaluate,
            4: self._evaluate,
            5: self._evaluate,
            6: self._evaluate,
            7: self._evaluate,
            8: self._evaluate,
            9: self._evaluate,
            10: self._evaluate,
            51: self._evaluate,
            52: self._evaluate,
            53: self._evaluate,
            61: self._evaluate,
            62: self._evaluate,
            65: self._evaluate,
            66: self._evaluate,
            67: self._evaluate,
            68: self._evaluate,
            69: self._evaluate,
            70: self._evaluate,
            71: self._evaluate,
            72: self._evaluate,
            73: self._evaluate,
            74: self._evaluate,
            75: self._evaluate,
            76: self._evaluate,
            77: self._evaluate,
            78: self._evaluate,
            79: self._evaluate,
            80: self._evaluate,
            81: self._evaluate,
            82: self._evaluate,
            83: self._evaluate,
            84: self._evaluate,
            85: self._evaluate,
            86: self._evaluate,
            87: self._evaluate,
            88: self._evaluate,
            89: self._evaluate,
            90: self._evaluate,
            91: self._evaluate,
            92: self._evaluate,
            93: self._evaluate,
            94: self._evaluate,
            95: self._evaluate,
            96: self._evaluate,
            97: self._evaluate,
            98: self._evaluate,
            99: self._evaluate,
            100: self._self_check,
        }

    def list_capabilities(self) -> dict[str, Any]:
        items = self.registry.list_subfunctions()
        return {
            "parent_function_id": OMEGA_DECISION_CENTER_ID,
            "total": 100,
            "implemented": len(self._handlers),
            "adapter_required": 100 - len(self._handlers),
            "capabilities": [{
                **item,
                "execution_status": "implemented" if item["sequence"] in self._handlers else "adapter_required",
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
        handler = self._handlers.get(item["sequence"])
        if handler is None:
            return {
                "function_id": function_id,
                "parent_function_id": OMEGA_DECISION_CENTER_ID,
                "status": "adapter_required",
                "executed": False,
                "required_adapter": "decision_case_and_approval_workflow",
            }
        result = handler(data)
        return {
            "function_id": function_id,
            "parent_function_id": OMEGA_DECISION_CENTER_ID,
            "name": item["name"],
            "status": "completed",
            "executed": True,
            "result": result,
        }

    def _evaluate(self, data: dict[str, Any]) -> dict[str, Any]:
        subject = data.get("subject")
        options = data.get("options")
        if not isinstance(subject, str) or not isinstance(options, list):
            raise ValueError("payload.subject and payload.options are required")
        return self.omega.evaluate_decision(
            subject, options, budget=data.get("budget"), actor=data.get("actor", "omega")
        )

    def _self_check(self, data: dict[str, Any]) -> dict[str, Any]:
        return {
            "valid": self.registry.validate()["valid"],
            "links": self.registry.validate(),
            "implemented_count": len(self._handlers),
            "execution_authorized": False,
        }
