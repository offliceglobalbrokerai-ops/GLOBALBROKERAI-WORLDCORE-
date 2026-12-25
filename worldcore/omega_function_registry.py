"""Declarative parent-child function registry for PICO–OMEGA Central Brain.

The registry guarantees catalog identity and parent linkage. It does not claim
that every listed capability has an executable implementation.
"""
from __future__ import annotations

from typing import Any

PICO_OMEGA_CENTRAL_BRAIN_ID = "pico.omega.central_brain"
PICO_OMEGA_CENTRAL_BRAIN_NAME = "PICO – OMEGA Central Brain"

_SUBFUNCTION_NAMES = [
    "Příjem systémových příkazů",
    "Rozpoznání požadavků",
    "Analýza příkazů",
    "Klasifikace požadavků",
    "Určení cíle příkazu",
    "Kontrola platnosti požadavku",
    "Prioritizace požadavků",
    "Rozdělení úkolů",
    "Plánování úkolů",
    "Centrální plánovač",
    "Řízení systémových modulů",
    "Evidence modulů",
    "Evidence funkcí",
    "Evidence podfunkcí",
    "Registrace nových funkcí",
    "Registrace podfunkcí",
    "Propojování funkcí",
    "Kontrola propojení",
    "Správa závislostí",
    "Kontrola kompatibility",
    "Řízení AI agentů",
    "Přidělování agentů",
    "Výběr vhodného agenta",
    "Koordinace agentů",
    "Rozdělování práce agentům",
    "Kontrola výsledků agentů",
    "Hodnocení výsledků",
    "Schvalování výsledků",
    "Evidence práce agentů",
    "Řízení týmů agentů",
    "Centrální rozhodování",
    "Vyhodnocování možností",
    "Porovnávání řešení",
    "Hodnocení rizik",
    "Vyhodnocování důkazů",
    "Vysvětlení rozhodnutí",
    "Evidence rozhodnutí",
    "Kontrola rozhodnutí",
    "Předávání rozhodnutí",
    "Schvalovací proces",
    "Správa kontextu",
    "Správa systémové paměti",
    "Uchovávání historie",
    "Vyhledávání znalostí",
    "Propojování znalostí",
    "Kontrola zdrojů informací",
    "Aktualizace kontextu",
    "Rozpoznání konfliktů",
    "Řešení konfliktů",
    "Ověřování informací",
    "Bezpečnostní koordinace",
    "Kontrola oprávnění",
    "Kontrola přístupů",
    "Kontrola identit",
    "Správa bezpečnostních pravidel",
    "Vyhodnocování hrozeb",
    "Detekce anomálií",
    "Evidence bezpečnostních událostí",
    "Koordinace incidentů",
    "Bezpečnostní audit",
    "Monitorování systému",
    "Kontrola stavu modulů",
    "Kontrola dostupnosti služeb",
    "Sledování výkonu",
    "Sledování systémových zdrojů",
    "Detekce chyb",
    "Klasifikace chyb",
    "Koordinace oprav",
    "Řízení obnovy",
    "Kontrola záloh",
    "Správa pracovních procesů",
    "Řízení workflow",
    "Spouštění schválených procesů",
    "Kontrola průběhu úkolů",
    "Předávání úkolů",
    "Řízení front úkolů",
    "Správa termínů",
    "Koordinace zdrojů",
    "Kontrola dokončení",
    "Evidence výsledků",
    "Centrální komunikace modulů",
    "Komunikace mezi službami",
    "Správa API požadavků",
    "Řízení pluginů",
    "Připojování externích služeb",
    "Kontrola externích konektorů",
    "Správa integračních rozhraní",
    "Kontrola datových toků",
    "Synchronizace modulů",
    "Řízení systémových událostí",
    "Kontrola kvality",
    "Koordinace testování",
    "Kontrola výsledků testů",
    "Kontrola změn",
    "Evidence auditních záznamů",
    "Kontrola souladu pravidel",
    "Správa verzí",
    "Plánování rozvoje",
    "Koordinace aktualizací",
    "Centrální sebekontrola PICO–OMEGA"
]

def _build_catalog() -> tuple[dict[str, Any], ...]:
    return tuple(
        {
            "function_id": f"{PICO_OMEGA_CENTRAL_BRAIN_ID}.{index:03d}",
            "parent_function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
            "name": name,
            "kind": "subfunction",
            "sequence": index,
            "status": "registered",
        }
        for index, name in enumerate(_SUBFUNCTION_NAMES, start=1)
    )


class OmegaFunctionRegistry:
    """Read-only catalog with explicit, validated parent links."""

    parent = {
        "function_id": PICO_OMEGA_CENTRAL_BRAIN_ID,
        "name": PICO_OMEGA_CENTRAL_BRAIN_NAME,
        "kind": "main_function",
        "status": "registered",
    }

    def __init__(self) -> None:
        self._subfunctions = _build_catalog()
        self.validate()

    def list_subfunctions(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self._subfunctions]

    def get_subfunction(self, function_id: str) -> dict[str, Any] | None:
        for item in self._subfunctions:
            if item["function_id"] == function_id:
                return dict(item)
        return None

    def validate(self) -> dict[str, Any]:
        ids = [item["function_id"] for item in self._subfunctions]
        sequences = [item["sequence"] for item in self._subfunctions]
        if len(self._subfunctions) != 100:
            raise ValueError("PICO–OMEGA Central Brain must contain exactly 100 subfunctions")
        if len(ids) != len(set(ids)) or sequences != list(range(1, 101)):
            raise ValueError("subfunction identifiers and sequence numbers must be unique and ordered")
        if any(item["parent_function_id"] != self.parent["function_id"] for item in self._subfunctions):
            raise ValueError("every subfunction must link to the PICO–OMEGA Central Brain parent")
        return {
            "parent_function_id": self.parent["function_id"],
            "subfunction_count": len(self._subfunctions),
            "linked_count": sum(
                item["parent_function_id"] == self.parent["function_id"]
                for item in self._subfunctions
            ),
            "valid": True,
        }
