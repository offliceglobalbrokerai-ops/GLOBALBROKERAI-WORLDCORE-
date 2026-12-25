"""Registry for OMEGA Integration & Communication Center (function 009).

This is a declarative contract catalog. Registration does not imply that
connectors, transports, or external integrations are implemented or enabled.
"""
from __future__ import annotations

from typing import Any

OMEGA_INTEGRATION_CENTER_ID = "omega.integration_communication_center"
OMEGA_INTEGRATION_CENTER_NAME = "OMEGA Integration & Communication Center"

_NAMES = [
    "Registrace integračního kontraktu",
    "Evidence vlastníka integračního kontraktu",
    "Evidence účelu integračního kontraktu",
    "Klasifikace integračního kontraktu",
    "Evidence poskytovatele rozhraní",
    "Evidence konzumenta rozhraní",
    "Evidence hranice odpovědnosti integrace",
    "Evidence smluvního rozsahu integrace",
    "Evidence provozního prostředí integrace",
    "Evidence životního cyklu kontraktu",
    "Registrace API kontraktu",
    "Evidence API endpointu",
    "Evidence HTTP metody",
    "Evidence požadavkového schématu",
    "Evidence odpovědního schématu",
    "Evidence chybového schématu",
    "Evidence autentizačního požadavku",
    "Evidence autorizačního rozsahu",
    "Evidence limitů API",
    "Evidence verzovací strategie API",
    "Registrace datového kontraktu",
    "Evidence datového slovníku",
    "Evidence povinných datových polí",
    "Evidence volitelných datových polí",
    "Evidence datových typů",
    "Evidence povolených hodnot",
    "Evidence validačních pravidel polí",
    "Evidence pravidel null hodnot",
    "Evidence pravidel časových údajů",
    "Evidence pravidel lokalizace dat",
    "Registrace událostního kontraktu",
    "Evidence názvu události",
    "Evidence struktury událostního payloadu",
    "Evidence producenta události",
    "Evidence konzumentů události",
    "Evidence garance doručení",
    "Evidence pořadí událostí",
    "Evidence idempotentního klíče",
    "Evidence pravidel opakovaného doručení",
    "Evidence expirace události",
    "Registrace integračního adaptéru",
    "Evidence typu adaptéru",
    "Evidence vstupního mapování adaptéru",
    "Evidence výstupního mapování adaptéru",
    "Evidence transformace dat",
    "Evidence pravidel transformace",
    "Evidence ztrátovosti transformace",
    "Evidence chyb transformace",
    "Evidence kompatibility adaptéru",
    "Evidence verze adaptéru",
    "Validace syntaxe kontraktu",
    "Validace struktury kontraktu",
    "Validace povinných polí kontraktu",
    "Validace datových typů kontraktu",
    "Validace referenčních schémat",
    "Validace kompatibility změny",
    "Detekce breaking změny",
    "Detekce nekompatibilní verze",
    "Porovnání verzí kontraktu",
    "Ověření zpětné kompatibility kontraktu",
    "Registrace integrační závislosti",
    "Evidence směru závislosti",
    "Evidence kritičnosti závislosti",
    "Evidence náhradního rozhraní",
    "Evidence fallback kontraktu",
    "Evidence timeout politiky",
    "Evidence retry politiky",
    "Evidence circuit-breaker politiky",
    "Evidence limitů přenosu",
    "Evidence pravidel throttlingu",
    "Registrace konektoru",
    "Evidence typu konektoru",
    "Evidence schopností konektoru",
    "Evidence omezení konektoru",
    "Evidence podporovaných operací",
    "Evidence nepodporovaných operací",
    "Evidence požadovaných tajemství bez jejich ukládání",
    "Evidence referencí na správce tajemství",
    "Kontrola dostupnosti konektoru",
    "Kontrola stavu konektoru",
    "Kontrola integrity integrační konfigurace",
    "Kontrola souladu integrační konfigurace",
    "Kontrola oddělení tenantů integrace",
    "Kontrola izolace integračních dat",
    "Kontrola ochrany přenášených dat",
    "Kontrola šifrovacích požadavků",
    "Kontrola retenčních požadavků",
    "Kontrola auditovatelnosti integrace",
    "Evidence integračního testovacího scénáře",
    "Evidence výsledku integračního testu",
    "Generování katalogu integračních kontraktů",
    "Generování přehledu API kompatibility",
    "Generování přehledu konektorů",
    "Generování přehledu integračních závislostí",
    "Generování přehledu nekompatibilit",
    "Generování reportu kvality kontraktů",
    "Archivace nahrazeného kontraktu",
    "Řízení vyřazení integrační verze",
    "Audit změn integračních kontraktů",
    "Centrální kontrola interoperability"
]


class OmegaIntegrationFunctionRegistry:
    parent = {
        "function_id": OMEGA_INTEGRATION_CENTER_ID,
        "name": OMEGA_INTEGRATION_CENTER_NAME,
        "kind": "main_function",
        "status": "registered",
        "depends_on": [
            "pico.omega.central_brain",
            "omega.governance_security_center",
            "omega.evidence_subfunction_control_center",
            "omega.resource_infrastructure_center",
        ],
    }

    def __init__(self) -> None:
        self._items = tuple({
            "function_id": f"{OMEGA_INTEGRATION_CENTER_ID}.{index:03d}",
            "parent_function_id": OMEGA_INTEGRATION_CENTER_ID,
            "name": name,
            "kind": "subfunction",
            "sequence": index,
            "status": "registered",
        } for index, name in enumerate(_NAMES, 1))
        self.validate()

    def list_subfunctions(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._items]

    def get_subfunction(self, function_id: str) -> dict[str, Any] | None:
        return next((dict(item) for item in self._items if item["function_id"] == function_id), None)

    def validate(self) -> dict[str, Any]:
        ids = [item["function_id"] for item in self._items]
        sequences = [item["sequence"] for item in self._items]
        if len(self._items) != 100 or len(ids) != len(set(ids)) or sequences != list(range(1, 101)):
            raise ValueError("OMEGA Integration Center must contain exactly 100 unique ordered subfunctions")
        if len({item["name"].casefold() for item in self._items}) != 100:
            raise ValueError("OMEGA Integration Center subfunction names must be unique")
        if any(item["parent_function_id"] != self.parent["function_id"] for item in self._items):
            raise ValueError("Integration Center subfunction parent linkage is invalid")
        return {
            "parent_function_id": self.parent["function_id"],
            "subfunction_count": 100,
            "linked_count": 100,
            "depends_on": list(self.parent["depends_on"]),
            "valid": True,
        }
