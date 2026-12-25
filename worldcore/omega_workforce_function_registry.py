"""Registry for OMEGA Autonomous Agent & Workforce Center (function 007)."""
from __future__ import annotations

from typing import Any

OMEGA_WORKFORCE_CENTER_ID = "omega.autonomous_agent_workforce_center"
OMEGA_WORKFORCE_CENTER_NAME = "OMEGA Autonomous Agent & Workforce Center"

_NAMES = [
    "Centrální registr AI agentů",
    "Evidence identit agentů",
    "Evidence verzí agentů",
    "Evidence stavů agentů",
    "Katalog agentních schopností",
    "Katalog pracovních domén",
    "Evidence vlastníků agentů",
    "Evidence provozních profilů",
    "Kontrola úplnosti registru",
    "Přehled celé agentní flotily",
    "Definice nového agenta",
    "Validace konfigurace agenta",
    "Výběr jazykového profilu",
    "Výběr pracovního zaměření",
    "Nastavení limitů agenta",
    "Nastavení časových limitů",
    "Nastavení priorit agenta",
    "Kontrola oprávnění profilu",
    "Kontrola bezpečnostních omezení",
    "Návrh konfigurace agenta",
    "Evidence pracovních úloh",
    "Validace zadání úlohy",
    "Klasifikace typu úlohy",
    "Klasifikace priority úlohy",
    "Kontrola vstupních dat",
    "Kontrola požadovaného výstupu",
    "Kontrola závislostí úlohy",
    "Příprava požadavku na přidělení",
    "Přehled čekajících úloh",
    "Evidence výsledků přidělení",
    "Monitorování stavu agentů",
    "Přehled dostupnosti agentů",
    "Kontrola vytížení agentů",
    "Přehled aktivních úloh",
    "Kontrola souběžných úloh",
    "Přehled front práce",
    "Kontrola časových limitů agentů",
    "Detekce nečinných agentů",
    "Detekce přetížených agentů",
    "Koordinační diagnostika",
    "Evidence pracovních týmů",
    "Návrh složení týmu",
    "Kontrola kompatibility schopností",
    "Rozdělení rolí v týmu",
    "Kontrola duplicitních rolí",
    "Evidence týmových závislostí",
    "Přehled týmových úloh",
    "Přehled týmových výsledků",
    "Kontrola úplnosti týmové práce",
    "Vyhodnocení týmové spolupráce",
    "Evidence pracovních postupů",
    "Validace kroků workflow",
    "Kontrola návaznosti kroků",
    "Kontrola podmínek workflow",
    "Přehled stavu workflow",
    "Evidence čekajících kroků",
    "Evidence dokončených kroků",
    "Evidence neúspěšných kroků",
    "Kontrola opakování úloh",
    "Návrh obnovy workflow",
    "Kontrola oprávnění před spuštěním",
    "Kontrola schválení agentního úkolu",
    "Kontrola rozsahu požadované akce",
    "Kontrola bezpečnostní politiky",
    "Kontrola auditovatelnosti",
    "Evidence požadavků na schválení",
    "Detekce nepovolených požadavků",
    "Kontrola oddělení pravomocí agentů",
    "Kontrola zásady nejnižších oprávnění",
    "Bezpečnostní souhrn agentní práce",
    "Evidence výsledků agentů",
    "Kontrola úplnosti výsledků",
    "Kontrola formátu výstupů",
    "Kontrola návaznosti na zadání",
    "Evidence chyb agentů",
    "Klasifikace provozních chyb",
    "Přehled opakovaných selhání",
    "Měření doby zpracování",
    "Přehled využití kapacit",
    "Hodnocení provozní spolehlivosti",
    "Detekce konfliktů mezi úlohami",
    "Detekce konfliktů zdrojů",
    "Evidence blokovaných úloh",
    "Analýza příčin blokování",
    "Návrh bezpečného opakování",
    "Návrh obnovy přerušené práce",
    "Kontrola konzistence stavu",
    "Kontrola osiřelých úloh",
    "Evidence eskalací",
    "Návrh řešení konfliktu",
    "Centrální přehled AI Workforce",
    "Souhrn agentních schopností",
    "Souhrn pracovních front",
    "Souhrn týmových kapacit",
    "Souhrn provozních rizik",
    "Souhrn výsledků agentů",
    "Přehled požadavků na lidské schválení",
    "Generování provozního reportu",
    "Návrh optimalizace pracovní flotily",
    "Centrální koordinace AI Workforce"
]


class OmegaWorkforceFunctionRegistry:
    parent = {
        "function_id": OMEGA_WORKFORCE_CENTER_ID,
        "name": OMEGA_WORKFORCE_CENTER_NAME,
        "kind": "main_function",
        "status": "registered",
        "depends_on": [
            "pico.omega.central_brain",
            "omega.decision_center",
            "omega.governance_security_center",
            "omega.execution_operations_center",
            "omega.evidence_subfunction_control_center",
            "omega.intelligence_evolution_center",
        ],
    }

    def __init__(self) -> None:
        self._items = tuple({
            "function_id": f"{OMEGA_WORKFORCE_CENTER_ID}.{i:03d}",
            "parent_function_id": OMEGA_WORKFORCE_CENTER_ID,
            "name": name,
            "kind": "subfunction",
            "sequence": i,
            "status": "registered",
            "execution_status": "native_read_only_handler",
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
            raise ValueError("OMEGA Workforce Center must contain exactly 100 unique ordered subfunctions")
        if any(item["parent_function_id"] != self.parent["function_id"] for item in self._items):
            raise ValueError("Workforce Center subfunction parent linkage is invalid")
        return {
            "parent_function_id": self.parent["function_id"],
            "subfunction_count": 100,
            "linked_count": 100,
            "depends_on": list(self.parent["depends_on"]),
            "valid": True,
        }
